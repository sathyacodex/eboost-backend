from django.db import models

class Event(models.Model):
    datetime = models.DateTimeField()
    deviceType = models.CharField(max_length=10)
    customer = models.CharField(max_length=20)
    location = models.CharField(max_length=20)
    system   = models.CharField(max_length=20)
    msgsrc   = models.CharField(max_length=20,null=True)
    message  = models.TextField(null=True)
    messagebody  = models.TextField(null=True)
    def __str__(self):
        return f"{self.datetime} - {self.deviceType}"

