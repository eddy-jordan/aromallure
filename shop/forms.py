from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Order


class SignUpForm(UserCreationForm):
    """Extends Django's built-in UserCreationForm to also collect an email.
    Django's default version only asks for username + password."""

    email = forms.EmailField(required=True, help_text="Used for order confirmations.")

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2')

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
        return user


class CheckoutForm(forms.ModelForm):
    """What checkout asks: delivery or pickup, and who the order is for. The
    address is only needed for a delivery."""

    fulfilment = forms.ChoiceField(
        choices=Order.FULFILMENT_CHOICES, widget=forms.RadioSelect,
        error_messages={'required': 'Choose delivery or pickup.'})

    class Meta:
        model = Order
        fields = ['fulfilment', 'full_name', 'email', 'shipping_address', 'phone_number']
        labels = {'email': 'Email (optional)'}
        # autocomplete lets the phone fill these in with one tap
        widgets = {
            'full_name': forms.TextInput(attrs={'autocomplete': 'name'}),
            'email': forms.EmailInput(attrs={'autocomplete': 'email'}),
            'shipping_address': forms.Textarea(attrs={'rows': 3, 'autocomplete': 'street-address'}),
            'phone_number': forms.TextInput(attrs={'type': 'tel', 'autocomplete': 'tel'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Neither is ticked to begin with, so the customer really does choose.
        self.initial.pop('fulfilment', None)

    def clean(self):
        data = super().clean()
        if data.get('fulfilment') == 'PICKUP':
            data['shipping_address'] = ''
        elif data.get('fulfilment') == 'DELIVERY' and not data.get('shipping_address'):
            self.add_error('shipping_address', 'Tell us where to deliver it.')
        return data
