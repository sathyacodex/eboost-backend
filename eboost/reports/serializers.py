from rest_framework import serializers
from sharedapp.models import ReportSchedule,ReportLog
import base64
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile



class ReportScheduleSerializer(serializers.ModelSerializer):
    report_type_label = serializers.CharField(source='get_report_type_display', read_only=True)
   
    email_to = serializers.ListField(
        child=serializers.EmailField(),
        required=False,
        allow_null=True
    )
    column_headers = serializers.ListField(
        child=serializers.DictField(child=serializers.CharField()),
        required=False,
        allow_null=True,
        help_text='List of {"headerText": ..., "headerValue": ...} objects'
    )
    created_by = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="User who created this report schedule"
    )

    filter_customer_type = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="Optional filter type to differentiate customer data logic"
    )
    class Meta:
        model = ReportSchedule
        fields = "__all__"

  
def validate(self, attrs):
    is_periodic = attrs.get('is_periodic', True)

    if is_periodic:
        recurrence = attrs.get('recurrence')
        if not recurrence:
            raise serializers.ValidationError({'recurrence': "Recurrence is required for periodic reports."})

        if recurrence in ['daily', 'weekly', 'monthly', 'yearly']:
            if not attrs.get('hour'):
                raise serializers.ValidationError({'hour': f"Hour is required for {recurrence} recurrence."})

        if not attrs.get('email_to'):
            raise serializers.ValidationError({'email_to': "Email To is required for periodic reports."})
    else:
        # If non-periodic, no need to validate recurrence/hour/email
        attrs['recurrence'] = None
        attrs['hour'] = None

    return attrs


class ReportLogSerializer(serializers.ModelSerializer):
    report_schedule = ReportScheduleSerializer(read_only=True)
   

    class Meta:
        model = ReportLog
        fields = '__all__'  
