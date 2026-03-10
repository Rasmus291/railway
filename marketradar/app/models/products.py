from django.db import models

class Products(models.Model):
    id = models.IntegerField(primary_key=True)
    name = models.CharField(max_length=255)
    

    def __str__(self):
        return self.name