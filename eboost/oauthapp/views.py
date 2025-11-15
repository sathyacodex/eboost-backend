from rest_framework import permissions


class SchemaAccessPermission(permissions.BasePermission):
    """Global schema persmission check. False = No permission"""

    def has_permission(self, request, view):
        # Views using this decorator must have "customer" header present in request
        if request.user.is_anonymous:
            return False  # "AnonymousUser" has no permission

        requested_schema = request.headers.get("customer", None)
        # Access to an individual schema
        if requested_schema:
            requested_schema = requested_schema.lower()
        if requested_schema == request.user.schema:
            return True
        # Access to all schema
        elif request.user.schema == "ALL":
            return True

        return False
