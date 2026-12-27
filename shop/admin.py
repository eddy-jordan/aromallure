from datetime import timedelta

from django import forms
from django.conf import settings
from django.db import models
from django.contrib import admin, messages
from django.contrib.auth.models import User, Group
from django.contrib.auth.admin import UserAdmin, GroupAdmin
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from .models import BannerImage, Combo, Diffuser, Maintenance, MysteryBox, Order, OrderItem, PaymentAttempt, Product, Sale, Season, Subscription, money_label
from .admin_site import aromallure_admin
from .banner import sized_url
from .brands import brand_suggestions


def mark_as_paid(modeladmin, request, queryset):
    """One-click action to confirm money received by hand (MoMo or bank)."""
    updated = 0
    for order in queryset.filter(status='PENDING'):
        order.status = 'PAID'
        kind = 'BANK' if order.payment_method == 'BANK' else 'MOMO'
        order.payment_reference = f'{kind}-MANUAL-{order.id}-{timezone.now().strftime("%Y%m%d%H%M")}'
        order.save(update_fields=['status', 'payment_reference'])
        try:
            from .emails import send_order_confirmation_email
            send_order_confirmation_email(order)
        except Exception:
            pass
        updated += 1
    modeladmin.message_user(
        request,
        f'{updated} order(s) marked as Paid and confirmation email sent to customer(s).'
    )

mark_as_paid.short_description = '✓ Mark selected orders as Paid (MoMo or bank money received)'


class BrandSuggestInput(forms.TextInput):
    """Brand text box with a drop-down of existing brands. Customers' brand pages
    group products by brand name, so picking an existing spelling instead of
    retyping it keeps one brand from splitting into several."""

    def render(self, name, value, attrs=None, renderer=None):
        attrs = {**(attrs or {}), 'list': 'brand-suggestions', 'autocomplete': 'off'}
        box = super().render(name, value, attrs, renderer)
        options = format_html_join('', '<option value="{}">', ((b,) for b in brand_suggestions()))
        return format_html('{}<datalist id="brand-suggestions">{}</datalist>', box, options)


@admin.action(description='Add selected perfumes to Designer / Niche')
def add_to_designer_niche(modeladmin, request, queryset):
    updated = queryset.update(category='designer_niche')
    modeladmin.message_user(request, f'{updated} perfume(s) added to Designer / Niche.')


@admin.action(description='Remove selected perfumes from Designer / Niche')
def remove_from_category(modeladmin, request, queryset):
    updated = queryset.filter(category='designer_niche').update(category='')
    modeladmin.message_user(request, f'{updated} perfume(s) removed from Designer / Niche.')


class ProductAdmin(admin.ModelAdmin):
    list_display        = ['name', 'brand', 'price', 'sale_price', 'stock', 'concentration', 'category', 'is_active', 'created_at']
    list_filter         = ['category', 'brand', 'concentration', 'is_active']
    search_fields       = ['name', 'brand', 'scent_notes']
    prepopulated_fields = {'slug': ('name',)}
    list_editable       = ['price', 'sale_price', 'stock', 'is_active']
    actions             = [add_to_designer_niche, remove_from_category]
    fields              = ['name', 'slug', 'brand', 'category', 'description', 'scent_notes',
                           'concentration', 'volume_ml', 'price', 'sale_price', 'stock',
                           'image_url', 'image', 'image_url_2', 'is_active']

    def get_queryset(self, request):
        # Mystery box prices, combos and diffusers are edited on their own pages.
        return super().get_queryset(request).filter(box__isnull=True, is_combo=False, is_diffuser=False)

    def change_view(self, request, object_id, form_url='', extra_context=None):
        # Links to a box price (dashboard low stock, an order's item) go to its box.
        if str(object_id).isdecimal():
            box_id = (Product.objects.filter(pk=object_id, box__isnull=False)
                      .values_list('box_id', flat=True).first())
            if box_id:
                return redirect(reverse(f'{self.admin_site.name}:shop_mysterybox_change', args=[box_id]))
            if Product.objects.filter(pk=object_id, is_combo=True).exists():
                return redirect(reverse(f'{self.admin_site.name}:shop_combo_change', args=[object_id]))
            if Product.objects.filter(pk=object_id, is_diffuser=True).exists():
                return redirect(reverse(f'{self.admin_site.name}:shop_diffuser_change', args=[object_id]))
        return super().change_view(request, object_id, form_url, extra_context)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == 'brand':
            kwargs['widget'] = BrandSuggestInput(attrs={'class': 'vTextField', 'maxlength': 100})
        return super().formfield_for_dbfield(db_field, request, **kwargs)


class ComboAdmin(admin.ModelAdmin):
    """Perfume combos: add a photo, a note of what is inside, a price and how
    many are in stock. They appear on the Combos page and the homepage."""
    list_display        = ['name', 'price', 'sale_price', 'stock', 'is_active', 'created_at']
    list_filter         = ['is_active']
    search_fields       = ['name', 'description']
    prepopulated_fields = {'slug': ('name',)}
    list_editable       = ['price', 'sale_price', 'stock', 'is_active']
    fields              = ['name', 'slug', 'description', 'price', 'sale_price', 'stock',
                           'image_url', 'image', 'image_url_2', 'is_active']

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == 'description':
            field.label = 'What is in the combo'
            field.help_text = ("For example: Dior Sauvage 100ml + Bleu de Chanel 50ml. "
                               "Press Enter to start a new line.")
        return field


class DiffuserForm(forms.ModelForm):
    # Size is optional for a diffuser: left empty, the shop shows no size at all.
    volume_ml = forms.IntegerField(label='Size (ml)', min_value=0, required=False,
                                   help_text="Optional. Leave empty to show no size.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk or not self.instance.volume_ml:
            self.initial['volume_ml'] = None

    def clean_volume_ml(self):
        return self.cleaned_data.get('volume_ml') or 0


class DiffuserAdmin(admin.ModelAdmin):
    """Diffusers: add one entry per flavour, with its photo, price and how many
    are in stock. They appear on the Diffusers page and the homepage."""
    form                = DiffuserForm
    list_display        = ['name', 'price', 'sale_price', 'stock', 'is_active', 'created_at']
    list_filter         = ['is_active']
    search_fields       = ['name', 'description']
    prepopulated_fields = {'slug': ('name',)}
    list_editable       = ['price', 'sale_price', 'stock', 'is_active']
    fields              = ['name', 'slug', 'description', 'volume_ml', 'price', 'sale_price', 'stock',
                           'image_url', 'image', 'image_url_2', 'is_active']

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == 'name':
            field.label = 'Flavour'
            field.help_text = 'For example: Vanilla. The shop adds the word "Diffuser" on orders.'
        if db_field.name == 'description':
            field.help_text = 'A short description of the scent. Press Enter to start a new line.'
        return field


@admin.action(description='Send a test reminder email now')
def send_test_reminder(modeladmin, request, queryset):
    from .reminders import compose, deliver, next_due, recipients
    today = timezone.localdate()
    for subscription in queryset:
        due = next_due(subscription, today)
        subject, body = compose(subscription, due, max((due - today).days, 0))
        try:
            deliver(f'[Test] {subject}', body)
        except Exception as error:
            modeladmin.message_user(request, f'Could not send the test for {subscription.name}: {error}', messages.ERROR)
        else:
            modeladmin.message_user(request, f'Test reminder for {subscription.name} sent to {", ".join(recipients())}.')


class SubscriptionAdmin(admin.ModelAdmin):
    """Services the shop pays for. Emails go out 5 days before, 3 days before and
    on the day each payment is due."""
    list_display = ['name', 'amount', 'next_payment', 'reminder_days', 'repeat_months', 'is_active', 'last_sent']
    list_editable = ['is_active']
    fields = ['name', 'used_for', 'amount', 'due_date', 'repeat_months', 'is_active']
    actions = [send_test_reminder]

    @admin.display(description='Next payment due')
    def next_payment(self, obj):
        from .reminders import next_due
        return next_due(obj, timezone.localdate())

    @admin.display(description='Emails go out on')
    def reminder_days(self, obj):
        from .reminders import STAGES, next_due
        today = timezone.localdate()
        due = next_due(obj, today)
        if not obj.is_active or due < today:
            return '-'
        days = [due - timedelta(days=before) for before in STAGES]
        return ', '.join(f'{day.day} {day:%b}' for day in days)

    @admin.display(description='Last reminder sent')
    def last_sent(self, obj):
        last = obj.reminders.first()
        return timezone.localtime(last.sent_at).strftime('%d %b %Y %H:%M') if last else '-'


class BoxPriceFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        seen = set()
        for form in self.forms:
            data = getattr(form, 'cleaned_data', None)
            if not data or data.get('DELETE') or data.get('price') is None:
                continue
            if data['price'] <= 0:
                raise forms.ValidationError('Each box price must be more than 0.')
            if data['price'] in seen:
                raise forms.ValidationError(
                    f"GH₵{money_label(data['price'])} is listed twice. Keep one row for each price.")
            seen.add(data['price'])


class BoxPriceInline(admin.TabularInline):
    model               = Product
    formset             = BoxPriceFormSet
    fields              = ['price', 'sale_price', 'stock']
    ordering            = ['price']
    extra               = 0
    verbose_name        = 'box price'
    verbose_name_plural = 'Box prices (GH₵) and how many of each are in stock'


class MysteryBoxAdmin(admin.ModelAdmin):
    list_display = ['name', 'is_active', 'prices', 'boxes_in_stock']
    fields       = ['name', 'slug', 'description', 'image_url', 'is_active']
    prepopulated_fields = {'slug': ('name',)}
    inlines      = [BoxPriceInline]

    @admin.display(description='Prices')
    def prices(self, obj):
        return obj.options.count()

    @admin.display(description='Boxes in stock')
    def boxes_in_stock(self, obj):
        return sum(o.stock for o in obj.options.all())


class SaleAdmin(admin.ModelAdmin):
    list_display = ['name', 'start', 'end', 'announce_days', 'is_active', 'status']
    list_filter  = ['is_active']
    fields       = ['name', 'start', 'end', 'announce_days', 'is_active']

    @admin.display(description='Status')
    def status(self, obj):
        if not obj.is_active:
            return 'Switched off'
        now = timezone.now()
        if now < obj.start:
            return 'Scheduled'
        if now < obj.end:
            return 'Live now'
        return 'Ended'


class SeasonAdmin(admin.ModelAdmin):
    list_display = ['name', 'theme', 'start', 'end', 'is_active', 'status']
    list_filter  = ['is_active']
    fields       = ['name', 'theme', 'start', 'end', 'is_active']

    @admin.display(description='Status')
    def status(self, obj):
        if not obj.is_active:
            return 'Switched off'
        now = timezone.now()
        if now < obj.start:
            return 'Scheduled'
        if now < obj.end:
            return 'Live now'
        return 'Ended'


class BannerImageAdmin(admin.ModelAdmin):
    list_display       = ['thumbnail', 'label', 'sort_order', 'is_active']
    list_display_links = ['thumbnail', 'label']
    list_editable      = ['sort_order', 'is_active']
    fields             = ['image_url', 'picture', 'label', 'sort_order', 'is_active']
    readonly_fields    = ['picture']
    formfield_overrides = {models.URLField: {'widget': forms.URLInput(attrs={'style': 'width: 100%; max-width: 640px;'})}}

    @admin.display(description='Photo')
    def thumbnail(self, obj):
        return format_html(
            '<img src="{}" alt="" style="width:88px;height:48px;object-fit:cover;border-radius:4px">',
            sized_url(obj.image_url, 240))

    @admin.display(description='Current photo')
    def picture(self, obj):
        if not obj.pk:
            return 'Save to see the photo here.'
        return format_html(
            '<img src="{}" alt="" style="max-width:360px;max-height:220px;border-radius:6px">',
            sized_url(obj.image_url, 720))


class OrderItemInline(admin.TabularInline):
    model           = OrderItem
    extra           = 0
    readonly_fields = ['product_name', 'unit_price', 'subtotal']

    def subtotal(self, obj):
        # The "add another item" row is a blank OrderItem with no price yet;
        # computing its subtotal used to crash every order page with a 500.
        return obj.subtotal if obj.unit_price is not None else '-'


class PaymentAttemptInline(admin.TabularInline):
    """What happened when the customer tried to pay online. Read only."""
    model               = PaymentAttempt
    extra               = 0
    can_delete          = False
    fields              = ['reference', 'amount', 'status', 'provider_transaction_id', 'created_at']
    readonly_fields     = fields
    verbose_name_plural = 'Online payment attempts (Moolre)'

    def has_add_permission(self, request, obj=None):
        return False


class OrderAdmin(admin.ModelAdmin):
    list_display    = ['id', 'account', 'full_name', 'status', 'fulfilment', 'payment_method',
                       'payment_reference', 'total_price', 'created_at']
    list_filter     = ['status', 'fulfilment', 'payment_method', 'created_at']
    search_fields   = ['full_name', 'user__username', 'email', 'phone_number', 'payment_reference']
    inlines         = [OrderItemInline, PaymentAttemptInline]
    readonly_fields = ['total_price', 'payment_reference', 'created_at', 'updated_at', 'payment_link']
    actions         = [mark_as_paid]

    @admin.display(description='Payment link')
    def payment_link(self, obj):
        """For an unpaid order, a link to copy and send to the customer. It is text
        rather than a link so that the owner doesn't open it herself by mistake."""
        if not obj.pk or obj.status != 'PENDING':
            return '-'
        if obj.user_id is None:
            path, note = reverse('guest_order', args=[obj.pk, obj.guest_key()]), ''
        else:
            path, note = reverse('payment_initiate', args=[obj.pk]), ' They will be asked to log in.'
        return format_html(
            '<span style="user-select:all; word-break:break-all">{}</span>'
            '<div class="help">Copy this and send it to the customer so they can pay.{}</div>',
            settings.SITE_URL.rstrip('/') + path, note)

    @admin.display(description='Account', ordering='user')
    def account(self, obj):
        return obj.user or 'Guest'


class MaintenanceAdmin(admin.ModelAdmin):
    """One switch, so clicking "Maintenance page" opens it straight away."""
    fields          = ['is_on', 'message', 'preview']
    readonly_fields = ['preview']

    @admin.display(description='Preview')
    def preview(self, obj):
        return format_html('<a href="{}" target="_blank">See what visitors will see &#8599;</a>',
                           reverse('maintenance_preview'))

    def changelist_view(self, request, extra_context=None):
        page, _ = Maintenance.objects.get_or_create(pk=1)
        return redirect(reverse(f'{self.admin_site.name}:shop_maintenance_change', args=[page.pk]))

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


aromallure_admin.register(Maintenance, MaintenanceAdmin)
aromallure_admin.register(Sale, SaleAdmin)
aromallure_admin.register(Season, SeasonAdmin)
aromallure_admin.register(BannerImage, BannerImageAdmin)
aromallure_admin.register(Product, ProductAdmin)
aromallure_admin.register(MysteryBox, MysteryBoxAdmin)
aromallure_admin.register(Combo, ComboAdmin)
aromallure_admin.register(Diffuser, DiffuserAdmin)
aromallure_admin.register(Subscription, SubscriptionAdmin)
aromallure_admin.register(Order, OrderAdmin)
aromallure_admin.register(User, UserAdmin)
aromallure_admin.register(Group, GroupAdmin)
