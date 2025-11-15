from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from django_tenants.utils import schema_context, get_tenant_model
from .serializer import TelemetryPayloadsSerializer, TelemetryTopicsSerializer

from .models import TelemetryPayloads, TelemetryTopics
import yaml
import os


@api_view(["POST"])
def store_topic(request, customer_name, site_id, generator_name):
    """Store/update topic - just update timestamp"""
    topic = request.data.get("topic")
    validation_source = request.data.get("validation_source")

    if validation_source != "customer_list":
        return Response({"message": "Skipped storage for unknown customer"})

    with schema_context(customer_name):
        obj, created = TelemetryTopics.objects.get_or_create(
            customer_name=customer_name,
            site_id=site_id,
            generator_name=generator_name,
            topic=topic,
            defaults={"timestamp": timezone.now()},
        )

        if not created:
            # Just update timestamp - no additional fields
            obj.timestamp = timezone.now()
            obj.save()

        return Response(TelemetryTopicsSerializer(obj).data)


# Sequential storage of all payloads - old method
# @api_view(["POST"])
# def store_payload(request, customer_name, site_id, generator_name):
#     """
#     Store site payload data sequentially.
#     NEW endpoint for payload storage.
#     """
#     topic = request.data.get("topic")
#     payload = request.data.get("payload")
#     validation_source = request.data.get("validation_source")
#
#     if not customer_name or not topic or not site_id or payload is None:
#         return Response(
#             {"error": "customer_name, topic, site_id, and payload are required"},
#             status=status.HTTP_400_BAD_REQUEST
#         )
#
#     # Only store for validated customers
#     if validation_source != "customer_list":
#         return Response(
#             {"message": "Skipped payload storage for unknown customer"},
#             status=status.HTTP_200_OK
#         )
#
#     with schema_context(customer_name):
#         # Always create new payload entry for sequential storage
#         payload_obj = TelemetryPayloads.objects.create(
#             customer_name=customer_name,
#             site_id=site_id,
#             generator_name=generator_name,
#             topic=topic,
#             payload=payload,
#             timestamp=timezone.now()
#         )
#
#         serializer = TelemetryPayloadsSerializer(payload_obj)
#         return Response(serializer.data, status=status.HTTP_201_CREATED)


# only keep latest payload per key
from loguru import logger
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from django.utils import timezone


@api_view(["POST"])
def store_payload(request, customer_name, site_id, generator_name):
    """
    Store/Update latest telemetry payload value.
    Keeps only the most recent value per metric key.
    """
    topic = request.data.get("topic")
    payload = request.data.get("payload")
    validation_source = request.data.get("validation_source")

    # Log incoming request
    # logger.info(
    #     f"Received telemetry | Customer: {customer_name} | Site: {site_id} | "
    #     f"Generator: {generator_name} | Topic: {topic} | Validation: {validation_source}"
    # )

    if not customer_name or not topic or not site_id or payload is None:
        logger.warning(
            f"Missing required fields | Customer: {customer_name} | Site: {site_id}"
        )
        return Response(
            {"error": "customer_name, topic, site_id, and payload are required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if validation_source != "customer_list":
        logger.debug(f"Skipped unknown customer: {customer_name}")
        return Response(
            {"message": "Skipped payload storage for unknown customer"},
            status=status.HTTP_200_OK,
        )

    # Extract key from payload
    payload_key = payload.get("key")
    if not payload_key:
        logger.error(
            f"Payload missing 'key' field | Customer: {customer_name} | Payload: {payload}"
        )
        return Response(
            {"error": "payload must contain 'key' field"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    payload_value = payload.get("value", None)

    logger.debug(f"Processing | Key: {payload_key} | Value: {payload_value}")

    try:
        with schema_context(customer_name):
            # Update if exists, create if new - automatically keeps only latest
            payload_obj, created = TelemetryPayloads.objects.update_or_create(
                # Lookup fields (unique combination)
                customer_name=customer_name,
                site_id=site_id,
                generator_name=generator_name,
                topic=topic,
                payload_key=payload_key,
                # Fields to set/update
                defaults={
                    "payload": payload,
                    "payload_value": payload_value,
                    "timestamp": timezone.now(),
                },
            )

            action = "Created" if created else "Updated"
            # logger.success(
            #     f"{action} telemetry | ID: {payload_obj.id} | Customer: {customer_name} | "
            #     f"Site: {site_id} | Generator: {generator_name} | Key: {payload_key} | "
            #     f"Value: {payload_value}"
            # )

            serializer = TelemetryPayloadsSerializer(payload_obj)

            # Return 200 for updates, 201 for creates
            response_status = status.HTTP_201_CREATED if created else status.HTTP_200_OK
            return Response(serializer.data, status=response_status)

    except Exception as e:
        logger.exception(
            f"Failed to store telemetry | Customer: {customer_name} | Site: {site_id} | "
            f"Generator: {generator_name} | Key: {payload_key} | Error: {str(e)}"
        )
        return Response(
            {"error": f"Database error: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# old method - complex SQL with window functions
from django.db import connection


@api_view(["GET"])
def get_site_payloads(request, customer_name):
    site_id = request.GET.get("site_id", None)
    topic_filter = request.GET.get("topic", None)
    latest_only = request.GET.get("latest", "false").lower() == "true"

    with schema_context(customer_name):
        if latest_only and site_id:
            with connection.cursor() as cursor:
                sql = """
                    SELECT id, customer_name, site_id, generator_name, 
                           topic, payload, timestamp
                    FROM (
                        SELECT id, customer_name, site_id, generator_name, 
                               topic, payload, timestamp,
                               ROW_NUMBER() OVER (
                                   PARTITION BY generator_name, payload->>'key'
                                   ORDER BY timestamp DESC
                               ) AS rn
                        FROM telemetry_payloads
                        WHERE customer_name = %s AND site_id = %s
                """
                params = [customer_name, site_id]

                if topic_filter:
                    sql += " AND topic ILIKE %s"
                    params.append(f"%{topic_filter}%")

                sql += """
                        ) sub
                        WHERE rn = 1
                """

                cursor.execute(sql, params)
                columns = [col[0] for col in cursor.description]
                results = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return Response(
                {
                    "customer_name": customer_name,
                    "site_id": site_id,
                    "mode": "latest_equipment_values",
                    "total_records": len(results),
                    "payloads": results,
                },
                status=status.HTTP_200_OK,
            )

        else:
            # Regular query - all records
            queryset = TelemetryPayloads.objects.filter(customer_name=customer_name)

            if site_id:
                queryset = queryset.filter(site_id=site_id)
            if topic_filter:
                queryset = queryset.filter(topic__icontains=topic_filter)

            queryset = queryset.order_by("-timestamp")[:100]
            serializer = TelemetryPayloadsSerializer(queryset, many=True)

            return Response(
                {
                    "customer_name": customer_name,
                    "site_id": site_id if site_id else "ALL",
                    "mode": "all_records",
                    "total_records": queryset.count(),
                    "payloads": serializer.data,
                },
                status=status.HTTP_200_OK,
            )


@api_view(["GET"])
def get_all_customers_payloads(request):
    """
    Get payloads for all customers (all schemas except public)
    """
    topic_filter = request.GET.get("topic", None)
    latest_only = request.GET.get("latest", "false").lower() == "true"
    limit = int(request.GET.get("limit", 100))

    # Get all schemas except public and system schemas
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT schema_name 
            FROM information_schema.schemata 
            WHERE schema_name NOT IN ('public', 'information_schema', 'pg_catalog', 'pg_toast')
            ORDER BY schema_name
        """
        )
        schemas = [row[0] for row in cursor.fetchall()]

    all_results = []

    for customer_name in schemas:
        try:
            with schema_context(customer_name):
                if latest_only:
                    # Latest per equipment across all sites
                    with connection.cursor() as cursor:
                        sql = """
                            SELECT id, customer_name, site_id, generator_name, 
                                   topic, payload, timestamp
                            FROM (
                                SELECT id, customer_name, site_id, generator_name, 
                                       topic, payload, timestamp,
                                       ROW_NUMBER() OVER (
                                           PARTITION BY site_id, generator_name, payload->>'key'
                                           ORDER BY timestamp DESC
                                       ) AS rn
                                FROM telemetry_payloads
                                WHERE customer_name = %s
                        """
                        params = [customer_name]

                        if topic_filter:
                            sql += " AND topic ILIKE %s"
                            params.append(f"%{topic_filter}%")

                        sql += """
                                ) sub
                                WHERE rn = 1
                                LIMIT %s
                        """
                        params.append(limit)

                        cursor.execute(sql, params)
                        columns = [col[0] for col in cursor.description]
                        results = [dict(zip(columns, row)) for row in cursor.fetchall()]

                    all_results.append(
                        {
                            "customer_name": customer_name,
                            "mode": "latest_equipment_values",
                            "total_records": len(results),
                            "payloads": results,
                        }
                    )

                else:
                    # All records
                    queryset = TelemetryPayloads.objects.filter(
                        customer_name=customer_name
                    )

                    if topic_filter:
                        queryset = queryset.filter(topic__icontains=topic_filter)

                    queryset = queryset.order_by("-timestamp")[:limit]
                    serializer = TelemetryPayloadsSerializer(queryset, many=True)

                    all_results.append(
                        {
                            "customer_name": customer_name,
                            "mode": "all_records",
                            "total_records": queryset.count(),
                            "payloads": serializer.data,
                        }
                    )

        except Exception as e:
            # Skip schemas that don't have the expected tables
            continue

    return Response(
        {"total_customers": len(all_results), "customers_data": all_results},
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
def list_latest_payloads(request):
    """
    Get latest telemetry values for one or all customers.
    """
    customer_name = request.query_params.get("customer_name")
    site_id = request.query_params.get("site_id")
    generator_name = request.query_params.get("generator_name")
    topic_filter = request.query_params.get("topic")

    TenantModel = get_tenant_model()
    all_results = []

    tenants = (
        TenantModel.objects.filter(schema_name=customer_name)
        if customer_name
        else TenantModel.objects.exclude(schema_name="public")
    )

    for tenant in tenants:
        with schema_context(tenant.schema_name):
            queryset = TelemetryPayloads.objects.all()

            if site_id:
                queryset = queryset.filter(site_id=site_id)
            if generator_name:
                queryset = queryset.filter(generator_name=generator_name)
            if topic_filter:
                queryset = queryset.filter(topic__icontains=topic_filter)

            queryset = queryset.order_by("generator_name", "payload_key")
            serializer = TelemetryPayloadsSerializer(queryset, many=True)

            tenant_data = {"customer": tenant.schema_name, "data": serializer.data}
            all_results.append(tenant_data)

    return Response(all_results)


@api_view(["GET"])
def modal_config(request):
    """
    Get modal configuration from RemoteActions.yaml.
    Returns the full YAML data as JSON for UI consumption.
    """
    try:
        # Get the path to RemoteActions.yaml
        config_path = os.path.join(
            os.path.dirname(__file__), "config", "RemoteActions.yaml"
        )

        # Check if file exists
        if not os.path.exists(config_path):
            logger.error(f"RemoteActions.yaml not found at {config_path}")
            return Response(
                {"error": "Configuration file not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Read and parse YAML file
        with open(config_path, "r", encoding="utf-8") as file:
            config_data = yaml.safe_load(file)

        logger.info("Successfully loaded RemoteActions.yaml configuration")

        return Response(config_data, status=status.HTTP_200_OK)

    except yaml.YAMLError as e:
        logger.error(f"YAML parsing error: {str(e)}")
        return Response(
            {"error": f"Invalid YAML format: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    except Exception as e:
        logger.exception(f"Failed to load modal configuration: {str(e)}")
        return Response(
            {"error": f"Failed to load configuration: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
