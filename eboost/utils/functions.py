from collections import OrderedDict
from typing import Dict
from functools import wraps
from django.db import utils as db_utils
from django.core.exceptions import ImproperlyConfigured
from rest_framework.response import Response
from rest_framework import status
import re
import boto3
from typing import Dict
import requests
import json
import CONSTANTS

lambda_client = boto3.client("lambda")

# drf
from functools import wraps
from rest_framework.permissions import AllowAny
from rest_framework.decorators import permission_classes as drf_permission_classes


def make_unique_ordered(data: OrderedDict) -> OrderedDict:
    """below function loops through Django OrderedDict and remove duplicate enties. Pass OrderedDict as arg"""
    dict_list = [dict(item) for item in data]
    # Create a dictionary with unique 'value_name' entries
    unique_dict = {}
    for dictionary in dict_list:
        value_name = dictionary["value_name"]
        unique_dict[value_name] = dictionary
    # Convert the dictionary back to a list of Django OrderedDict objects
    unique_django_ordered_dict_list = [
        OrderedDict(item) for item in unique_dict.values()
    ]
    return unique_django_ordered_dict_list


def unique_sorted_valuenames(data) -> Dict:
    """
    Function: unique_sorted_valuenames
    Def: List of values after serialization from "OverallDataTableValueSerializer" after
    serializer.data. This is a list"""
    seen = set()
    unique_data = []
    for item in data:
        key = (item["value_name"], item["value_type"], item["source_id"])
        if key not in seen:
            seen.add(key)
            unique_data.append(item)
    sorted_data = sorted(unique_data, key=lambda x: x["value_name"])
    return sorted_data


def remove_ids(d):
    """Removes 'id' from querybulder json"""
    if isinstance(d, dict):
        return {key: remove_ids(value) for key, value in d.items() if key != "id"}
    elif isinstance(d, list):
        return [remove_ids(item) for item in d]
    else:
        return d


# FIXME: This is too general way of capturing customer not found error. It must be very speicif.
# TODO: Find way to trigger only the exception on ONLY customer not found and NOT any db_utils.ProgrammingError,ImproperlyConfigured
# TODO: It has seen that above errors also occur due to other reason, This is IMP!
def handle_customer_notfound(view_func):
    """Than writing try;except in all function views, add this decorator in with schema_context"""

    @wraps(view_func)
    def wrapper(*args, **kwargs):
        try:
            return view_func(*args, **kwargs)
        except (
            db_utils.ProgrammingError,
            ImproperlyConfigured,
        ) as e:
            # Check if the error message indicates a missing table
            error_message = str(e)
            print(e)
            return Response(
                "Requested customer not found!", status=status.HTTP_404_NOT_FOUND
            )

    return wrapper


def get_nested_value(data: dict, keys: list) -> str:
    """
    Helper function to get nested value from a dictionary given a list of keys.
    """
    for key in keys:
        if isinstance(data, dict):
            data = data.get(key, {})
        elif isinstance(data, list):
            # Take only Zeroth element if its a list
            # data = data[0].get(key, {}) # Explicitly take the 0th element
            data = data.get(key, [])  # Take entire array as it is
    return data


def validate_string_only(s):
    """Checks for 's' has only string and not a mixed string"""
    if s:
        return bool(re.fullmatch(r"[a-zA-Z]+", s))
    else:
        return False


def aws_email_trigger(
    payload: Dict,
    function_name: str,
) -> None:
    """Triggers given Lambda with payload"""
    lambda_client.invoke(
        FunctionName=function_name,
        InvocationType="Event",
        Payload=json.dumps(payload),
    )


def update_freshdesk_ticket(payload, ticketid):
    """Udpates an existing ticket"""
    freshdesk_api_header = {
        "Authorization": CONSTANTS.FRESHDESK_TOKEN,
        "Content-Type": "application/json",
    }
    response = requests.put(
        f"{CONSTANTS.FRESHDESK_API_ENDPOINT}/{ticketid}",
        json=payload,
        timeout=15,
        headers=freshdesk_api_header,
    )
    return response

def convert_ordered_dict(obj):
    """ Coverts ordered dict to normal dict"""
    if isinstance(obj, list):
        return [convert_ordered_dict(item) for item in obj]
    elif isinstance(obj, OrderedDict):
        return {k: convert_ordered_dict(v) for k, v in obj.items()}
    elif isinstance(obj, dict):
        return {k: convert_ordered_dict(v) for k, v in obj.items()}
    else:
        return obj
    

def convert_django_objs_to_dict(data: list):
    import json
    from django.core.serializers.json import DjangoJSONEncoder
    # First, convert to JSON string (handles datetime objects)
    # https://docs.djangoproject.com/en/5.1/topics/serialization/#djangojsonencoder
    json_str = json.dumps(data, cls=DjangoJSONEncoder)
    # Then convert back to Python dictionaries
    #ref: https://docs.python.org/3/library/json.html
    return json.loads(json_str)


def flexible_permissions(permission_classes=None):
    """ Wrapper function to handle permissions in a more flexible way."""
    if CONSTANTS.DISABLE_AUTH:
        return drf_permission_classes([AllowAny])
    return drf_permission_classes(permission_classes)