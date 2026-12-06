from django import forms
from django.core.validators import RegexValidator


class CheckoutForm(forms.Form):
    customer_name = forms.CharField(max_length=255, label='Full name')
    customer_email = forms.EmailField(label='Email')
    phone = forms.CharField(max_length=15, validators=[
        RegexValidator(r'^(?:\+91[ -]?)?[6-9][0-9]{9}$', 'Enter a valid Indian mobile number.'),
    ])
    shipping_address = forms.CharField(max_length=1000, widget=forms.Textarea(attrs={'rows': 3}))
    city = forms.CharField(max_length=100)
    state = forms.CharField(max_length=100)
    postal_code = forms.CharField(label='PIN code', max_length=6, validators=[
        RegexValidator(r'^[1-9][0-9]{5}$', 'Enter a valid six-digit PIN code.'),
    ])


    coupon_code = forms.CharField(max_length=30, label='Coupon code', required=False)


class ContactForm(forms.Form):
    name = forms.CharField(max_length=255)
    email = forms.EmailField()
    phone = forms.CharField(max_length=15, required=False)
    subject = forms.CharField(max_length=255)
    message = forms.CharField(max_length=5000)

class ReviewForm(forms.Form):
    rating = forms.TypedChoiceField(choices=[(value, str(value)) for value in range(1, 6)], coerce=int)
    comment = forms.CharField(max_length=1000, widget=forms.Textarea(attrs={'rows': 3}))

class TrackingForm(forms.Form):
    order_number = forms.RegexField(
        regex=r'^[Dd][Nn][Ii]-[0-9a-fA-F]{32}$',
        max_length=36,
        error_messages={'invalid': 'Enter the full DNI order number from your confirmation.'},
        widget=forms.TextInput(attrs={'placeholder': 'DNI-…', 'autocapitalize': 'characters', 'spellcheck': 'false'}),
    )
    email = forms.EmailField(label='Checkout email', widget=forms.EmailInput(attrs={'autocomplete': 'email'}))

    def clean_order_number(self):
        return self.cleaned_data['order_number'].upper()
