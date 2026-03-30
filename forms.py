from django import forms
from .models import ThriftedItem

class ThriftedItemForm(forms.ModelForm):
    class Meta:
        model = ThriftedItem
        fields = "__all__"
        exclude = ["seller", "created_at"]
