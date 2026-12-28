import re
from urllib.parse import quote
from django.core.exceptions import ValidationError
from django.utils.crypto import salted_hmac
from django.db import models
from django.contrib.auth.models import User
from django.urls import reverse
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from .sale import clear_sale_cache
from .season import clear_season_cache


class Sale(models.Model):
    """A scheduled sale campaign (Black Friday, Christmas, ...). It controls
    only the storefront banner, hero, entrance tagline and countdown, which
    switch on and off by these dates. It does not control prices: a product
    shows its sale price whenever one is entered on the product."""

    name = models.CharField(
        max_length=100,
        help_text="Shown to customers, e.g. 'Black Friday' or 'Christmas Sale'."
    )
    start = models.DateTimeField(
        help_text="The sale banner, hero and countdown switch on at this time. "
                  "Times are UTC, which is the same as Ghana time. This does not change prices."
    )
    end = models.DateTimeField(
        help_text="The banner, hero and countdown switch off automatically at this time. "
                  "This does not change prices: clear a product's sale price to end its discount."
    )
    announce_days = models.PositiveIntegerField(
        default=30,
        help_text="Show the 'starts in' banner and countdown this many days before the start. "
                  "Use 0 to show nothing until the sale begins."
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Untick to switch this sale off without deleting it."
    )

    class Meta:
        ordering = ['-start']

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        if self.start and self.end and self.end <= self.start:
            raise ValidationError({'end': 'The end time must be after the start time.'})


@receiver([post_save, post_delete], sender=Sale)
def _clear_sale_cache(sender, **kwargs):
    clear_sale_cache()


class Season(models.Model):
    """A seasonal look for the whole storefront (Christmas, ...): its colours,
    light touches such as gentle snow, and a greeting banner whenever no sale is
    running. It switches on and off by these dates and never touches prices."""

    THEME_CHOICES = [
        ('christmas', 'Christmas (green and gold)'),
        ('newyear', 'New Year (midnight and gold)'),
        ('valentine', "Valentine's (wine and rose)"),
    ]

    name = models.CharField(
        max_length=100,
        help_text="For your own reference, for example 'Christmas 2026'. Customers don't see it."
    )
    theme = models.CharField(max_length=20, choices=THEME_CHOICES, default='christmas')
    start = models.DateTimeField(
        help_text="The look switches on at this time. Times are UTC, which is the same as Ghana time."
    )
    end = models.DateTimeField(
        help_text="The look switches off by itself at this time."
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Untick to switch this look off without deleting it."
    )

    class Meta:
        ordering = ['-start']
        verbose_name = 'seasonal look'
        verbose_name_plural = 'seasonal looks'

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        if self.start and self.end and self.end <= self.start:
            raise ValidationError({'end': 'The end time must be after the start time.'})


@receiver([post_save, post_delete], sender=Season)
def _clear_season_cache(sender, **kwargs):
    clear_season_cache()


class BannerImage(models.Model):
    """A photo in the sliding background of the homepage banner. These are
    ordinary pictures the owner chooses (nothing to do with the perfumes), and
    can be added, reordered, hidden or removed at any time."""

    label = models.CharField(
        max_length=100, blank=True,
        help_text="Your own note to remember the photo, for example 'Gift boxes'. Customers don't see it."
    )
    image_url = models.URLField(
        max_length=500, verbose_name='Photo link',
        help_text="Paste a direct Cloudinary image link: upload the photo at cloudinary.com "
                  "(Assets, then Upload), then right-click it and choose Copy URL. Wide landscape "
                  "photos at least 1600 pixels across work best. Avoid words inside the photo: "
                  "the headline sits on top of it and phones crop the sides."
    )
    sort_order = models.PositiveIntegerField(
        default=0, help_text="Photos show in this order, lowest number first."
    )
    is_active = models.BooleanField(
        'Show', default=True, help_text="Untick to hide this photo without deleting it."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['sort_order', 'id']
        verbose_name = 'banner image'
        verbose_name_plural = 'banner images'

    def __str__(self):
        return self.label or self.image_url[:60]


def money_label(value):
    """2000 -> '2,000' and 2499.5 -> '2,499.50'."""
    return f'{value:,.0f}' if value == int(value) else f'{value:,.2f}'


class MysteryBox(models.Model):
    """One mystery box listing that customers see, offered at several prices.

    Each price is a Product row pointing back here (Product.box), so every price
    has its own stock and sale price and goes through the same cart, checkout and
    stock checks as a perfume. Those rows never appear among the perfumes."""

    name = models.CharField(max_length=100, default='Mystery Box')
    slug = models.SlugField(max_length=120, unique=True, blank=True,
                            help_text="Auto-generated from the name if left blank.")
    description = models.TextField(blank=True, help_text="Shown to customers on the box page.")
    image_url = models.URLField(
        max_length=500, blank=True, default='', verbose_name='Photo link',
        help_text="Paste a direct Cloudinary image URL here. "
                  "Upload your image at cloudinary.com → Assets → Upload, "
                  "then right-click the image → Copy URL."
    )
    is_active = models.BooleanField(
        'Show on the site', default=False,
        help_text="Tick when the photo and stock numbers are ready. Untick to hide the box."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']
        verbose_name_plural = 'Mystery boxes'

    def __str__(self):
        return self.name

    def option_name(self, price):
        """How one price is named in the cart, on orders and in emails."""
        return f'{self.name} (GH₵{money_label(price)})'

    def save(self, *args, **kwargs):
        if not self.slug:
            from django.utils.text import slugify
            base_slug = slugify(self.name) or 'mystery-box'
            slug = base_slug
            counter = 1
            while MysteryBox.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)
        # Renaming, showing or hiding the box carries through to every price.
        # Stock is deliberately not rewritten, so an order placed at the same
        # moment can't be overwritten.
        for option in self.options.all():
            option.box = self
            option.save(update_fields=['name', 'is_active', 'updated_at'])

    def get_absolute_url(self):
        return reverse('mystery_box', kwargs={'slug': self.slug})


class Product(models.Model):
    """A perfume listed in the store, or one price of a mystery box."""

    CONCENTRATION_CHOICES = [
        ('EDP', 'Eau de Parfum'),
        ('EDT', 'Eau de Toilette'),
        ('PARFUM', 'Parfum (Extrait)'),
        ('EDC', 'Eau de Cologne'),
    ]

    CATEGORY_CHOICES = [
        ('designer_niche', 'Designer / Niche'),
    ]

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True, blank=True,
                             help_text="Auto-generated from the name if left blank.")
    brand = models.CharField(max_length=100)
    category = models.CharField(
        max_length=20, choices=CATEGORY_CHOICES, blank=True, default='',
        help_text="Pick Designer / Niche to include this perfume when customers filter "
                  "by that category (testers belong here too). Leave empty for no category."
    )
    description = models.TextField()
    scent_notes = models.CharField(max_length=255, blank=True,
                                    help_text="e.g. 'Bergamot, Jasmine, Sandalwood'")
    concentration = models.CharField(max_length=10, choices=CONCENTRATION_CHOICES, default='EDP')
    volume_ml = models.PositiveIntegerField(default=50, help_text="Bottle size in millilitres")
    price = models.DecimalField(max_digits=8, decimal_places=2)
    sale_price = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True,
        help_text="Optional sale price. Shown (with the normal price crossed out) and "
                  "charged for as long as it is filled in. Clear it to go back to the "
                  "normal price. Must be lower than the normal price."
    )
    stock = models.PositiveIntegerField(default=0)
    image = models.ImageField(upload_to='products/', blank=True, null=True)
    image_url = models.URLField(
        max_length=500, blank=True, default='',
        help_text="Paste a direct Cloudinary image URL here. "
                  "Upload your image at cloudinary.com → Assets → Upload, "
                  "then right-click the image → Copy URL."
    )
    image_url_2 = models.URLField(
        'Second photo link', max_length=500, blank=True, default='',
        help_text="Optional second photo (another angle, the box, ...). Paste a Cloudinary "
                  "image link, the same way as the first. Customers can swipe or tap between "
                  "the two on the product page."
    )
    # No longer used: the floating bottles it controlled were taken out. The column stays (the
    # database does not allow a new perfume without it) so nothing has to change on deploy; a
    # later clean-up can drop it together with is_featured.
    float_bottle = models.BooleanField(
        'Float on the catalogue', default=True,
        help_text="On: the catalogue shows this perfume's photo with the background removed, so the bottle "
                  "floats on the card. Untick to keep the plain photo (for example if the cutout looks wrong). "
                  "Needs a Cloudinary photo link."
    )
    # No longer used: the 3D Featured collection it switched on was taken out. The column
    # stays so the database does not have to change; a later clean-up can drop it.
    is_featured = models.BooleanField(
        'Feature on the home page', default=False,
        help_text="Tick to show this perfume in the 3D Featured collection at the top of the home page. "
                  "The section appears once at least 3 perfumes with a photo are ticked; the newest 8 are shown."
    )
    is_active = models.BooleanField(default=True, help_text="Uncheck to hide from the store without deleting.")
    show_in_banner = models.BooleanField(
        'Show in banner', default=False,
        help_text="Slide this perfume's photo through the homepage banner. It needs a photo and "
                  "stock to appear. If more than 8 are ticked, the 8 newest show."
    )
    box = models.ForeignKey(
        MysteryBox, on_delete=models.CASCADE, null=True, blank=True,
        editable=False, related_name='options'
    )
    # A perfume combo is an ordinary Product (so the cart, stock, orders and
    # payments all work for it) kept out of the perfume collection and shown
    # on the Combos pages instead. Managed under "Perfume combos" in the admin.
    is_combo = models.BooleanField(default=False, editable=False)
    # A diffuser flavour works the same way: an ordinary Product kept out of the
    # perfumes and shown on the Diffusers pages. Managed under "Diffusers".
    is_diffuser = models.BooleanField(default=False, db_default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['box', 'price'], name='one_option_per_box_price',
                violation_error_message='This box already has that price.'
            ),
        ]

    def __str__(self):
        if self.box_id or self.is_combo or self.is_diffuser:
            return self.name
        return f"{self.brand} — {self.name}"

    def save(self, *args, **kwargs):
        if self.box_id:
            # A box price is named after its box, and shows or hides with it.
            self.name = self.box.option_name(self.price)
            self.is_active = self.box.is_active
        if self.pk is None and not self.category and 'tester' in self.name.lower() and not self.box_id and not self.is_combo and not self.is_diffuser:
            # A new tester joins Designer / Niche (editable afterwards in the admin).
            self.category = 'designer_niche'
        if not self.slug:
            from django.utils.text import slugify
            if self.is_combo:
                base_slug = slugify(f"combo-{self.name}")
            elif self.is_diffuser:
                base_slug = slugify(f"diffuser-{self.name}")
            else:
                base_slug = slugify(f"{self.brand}-{self.name}")
            slug = base_slug
            counter = 1
            while Product.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        if self.box_id:
            return self.box.get_absolute_url()
        if self.is_combo:
            return reverse('combo_detail', kwargs={'slug': self.slug})
        if self.is_diffuser:
            return reverse('diffuser_detail', kwargs={'slug': self.slug})
        return reverse('product_detail', kwargs={'slug': self.slug})

    @property
    def order_name(self):
        """The name written on orders and emails. A diffuser flavour called just
        "Vanilla" says it is a diffuser, so it is not mistaken for a perfume."""
        if self.is_diffuser and 'diffuser' not in self.name.lower():
            return f'{self.name} Diffuser'
        return self.name

    @property
    def in_stock(self):
        return self.stock > 0

    @property
    def photos(self):
        """The addresses of this product's photos, the main one first (one or two,
        or none)."""
        main = self.image_url or (self.image.url if self.image else '')
        return [url for url in (main, self.image_url_2) if url]

    def clean(self):
        super().clean()
        if self.sale_price is not None and self.price is not None and self.sale_price >= self.price:
            raise ValidationError({'sale_price': 'The sale price must be lower than the normal price.'})

    @property
    def on_sale(self):
        """True whenever a valid sale price has been entered (lower than the
        normal price). There is no time window: clearing the field is how a
        product goes back to its normal price."""
        return self.sale_price is not None and 0 < self.sale_price < self.price

    @property
    def current_price(self):
        """The price to charge right now: the sale price whenever one is
        entered, otherwise the normal price. Everything that bills a customer
        uses this."""
        return self.sale_price if self.on_sale else self.price

    @property
    def discount_percent(self):
        if not self.on_sale:
            return 0
        return int(round((self.price - self.sale_price) / self.price * 100))


class ComboManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_combo=True)


class Combo(Product):
    """A perfume combo: a photo, a short note of what is inside, a price and a
    stock count. It is a Product underneath (see Product.is_combo), so it goes in
    the cart and through checkout like anything else."""

    objects = ComboManager()

    class Meta:
        proxy = True
        verbose_name = 'perfume combo'
        verbose_name_plural = 'perfume combos'

    def save(self, *args, **kwargs):
        self.is_combo = True
        self.box = None
        super().save(*args, **kwargs)


class DiffuserManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_diffuser=True)


class Diffuser(Product):
    """One diffuser flavour: a photo, a short description, a price and a stock
    count. It is a Product underneath (see Product.is_diffuser), so it goes in
    the cart and through checkout like anything else."""

    objects = DiffuserManager()

    class Meta:
        proxy = True
        verbose_name = 'diffuser'
        verbose_name_plural = 'diffusers'

    def save(self, *args, **kwargs):
        self.is_diffuser = True
        self.box = None
        super().save(*args, **kwargs)


class Order(models.Model):
    """A placed order, created at checkout from the user's session cart."""

    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('PAID', 'Paid'),
        ('SHIPPED', 'Shipped'),
        ('DELIVERED', 'Delivered'),
        ('CANCELLED', 'Cancelled'),
    ]

    PAYMENT_METHOD_CHOICES = [
        ('MOMO', 'Mobile Money'),
        ('BANK', 'Bank (WhatsApp)'),
        ('CASH', 'Cash on Delivery'),
    ]

    FULFILMENT_CHOICES = [
        ('DELIVERY', 'Delivery'),
        ('PICKUP', 'Pickup'),
    ]

    # Empty for a guest: nobody has to sign up to buy.
    user             = models.ForeignKey(User, on_delete=models.CASCADE, related_name='orders',
                                         null=True, blank=True)
    # db_default: the old code, still serving while a deploy migrates, leaves this out.
    email            = models.EmailField(blank=True, default='', db_default='',
                                         help_text='For the order confirmation.')
    full_name        = models.CharField(max_length=150)
    # db_default: as with email above. Orders from before this were all deliveries.
    fulfilment       = models.CharField('Delivery or pickup', max_length=8, choices=FULFILMENT_CHOICES,
                                        default='DELIVERY', db_default='DELIVERY')
    shipping_address = models.TextField(blank=True)    # empty for a pickup
    phone_number     = models.CharField(max_length=30)
    status           = models.CharField(max_length=12, choices=STATUS_CHOICES, default='PENDING')
    payment_method   = models.CharField(max_length=10, choices=PAYMENT_METHOD_CHOICES, default='MOMO')
    # Paystack transaction reference — populated once payment is confirmed via webhook
    payment_reference = models.CharField(max_length=100, blank=True, default='')
    total_price      = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    created_at       = models.DateTimeField(auto_now_add=True)
    updated_at       = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        who = self.user.username if self.user else f'{self.full_name}, guest'
        return f"Order #{self.pk} — {who} ({self.status})"

    @property
    def whatsapp_link(self):
        """A WhatsApp chat with the customer, from a number typed the local way
        (024...) or with the country code. Empty if it doesn't look like a number."""
        digits = re.sub(r'\D', '', self.phone_number)
        if digits.startswith('00'):
            digits = digits[2:]
        elif digits.startswith('0'):
            digits = '233' + digits[1:]     # Ghana
        elif len(digits) == 9:
            digits = '233' + digits
        return f'https://wa.me/{digits}' if 11 <= len(digits) <= 15 else ''

    @property
    def pickup_chat_link(self):
        """For a paid pickup order: a WhatsApp chat with the shop, the order already
        typed in, to agree when and where to collect it. Empty otherwise."""
        if self.fulfilment != 'PICKUP' or self.status != 'PAID':
            return ''
        text = (f"Hi Aromallure, I've paid for Order #{self.pk} and I'd like to pick it up. "
                f"My name is {self.full_name}. What time can I come, and where?")
        return f'https://wa.me/233505519010?text={quote(text)}'

    @property
    def can_pay(self):
        """Still waiting for money. Not offered once a payment has arrived that the
        owner needs to look at, so nobody pays twice."""
        return self.status == 'PENDING' and not self.payment_attempts.filter(status='REVIEW').exists()

    @property
    def contact_email(self):
        """Where to write about this order; empty if the customer gave nothing."""
        return self.email or (self.user.email if self.user else '')

    def guest_key(self):
        """The secret part of a guest's link to their order. Order numbers can be
        guessed; this can't."""
        return salted_hmac('shop.guest-order', f'{self.pk}:{self.created_at.isoformat()}',
                           algorithm='sha256').hexdigest()[:32]

    def recalculate_total(self):
        total = sum(item.subtotal for item in self.items.all())
        self.total_price = total
        self.save(update_fields=['total_price'])
        return total


class OrderItem(models.Model):
    """A single product line within an order, with price captured at purchase time."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, related_name='order_items')
    product_name = models.CharField(max_length=150, help_text="Snapshot in case the product is later renamed/deleted")
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2,
                                      help_text="Price at the time of purchase, not the live product price")

    def __str__(self):
        return f"{self.quantity} x {self.product_name}"

    @property
    def subtotal(self):
        return self.unit_price * self.quantity


class PaymentAttempt(models.Model):
    """One try at paying an order online (through Moolre). The reference is ours
    and unique; Moolre sends it back so a payment can be matched to its order.
    Kept as a record so the owner can see what happened."""

    STATUS_CHOICES = [
        ('STARTED', 'Started'),
        ('PAID', 'Paid'),
        ('FAILED', 'Failed'),
        ('REVIEW', 'Needs review'),
    ]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='payment_attempts')
    reference = models.CharField(max_length=64, unique=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    checkout_url = models.URLField(max_length=500, blank=True, default='')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='STARTED')
    provider_transaction_id = models.CharField(max_length=100, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.reference} ({self.get_status_display()})'


class Subscription(models.Model):
    """A service the shop pays for. Reminder emails go out 5 days before, 3 days
    before and on the day each payment is due (see shop/reminders.py)."""

    name = models.CharField('Service', max_length=60)
    used_for = models.CharField(max_length=120, blank=True, help_text="For example: Website hosting.")
    amount = models.DecimalField('Amount (US$)', max_digits=8, decimal_places=2, null=True, blank=True)
    due_date = models.DateField(help_text="The next date payment is due.")
    repeat_months = models.PositiveSmallIntegerField(
        'Repeats every (months)', default=1,
        help_text="1 = every month, 3 = every three months. The reminders carry on by themselves "
                  "for each following date. Enter 0 for a one-off payment."
    )
    is_active = models.BooleanField('Send reminders', default=True)

    class Meta:
        ordering = ['due_date', 'name']
        verbose_name = 'payment reminder'
        verbose_name_plural = 'payment reminders'

    def __str__(self):
        return self.name


class ReminderSent(models.Model):
    """One reminder email that has gone out, so it is never sent twice."""

    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name='reminders')
    due_date = models.DateField()
    days_before = models.PositiveSmallIntegerField()
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-sent_at']
        constraints = [
            models.UniqueConstraint(fields=['subscription', 'due_date', 'days_before'], name='one_reminder_per_date_and_stage'),
        ]

    def __str__(self):
        return f'{self.subscription} {self.due_date} ({self.days_before} days before)'


class Maintenance(models.Model):
    """The "We'll be back soon" page. There is only ever one of these; the owner
    switches it on and off in the admin (see MaintenanceMiddleware)."""
    is_on = models.BooleanField(
        'Show the maintenance page', default=False,
        help_text='Tick and save to close the shop to visitors. Untick and save to open it again. '
                  'While you are logged in here, you can still browse the shop.')
    message = models.TextField(
        default='We are currently performing scheduled maintenance. Please check back soon.',
        help_text='What visitors read under "We\'ll Be Back Soon".')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Maintenance page'
        verbose_name_plural = 'Maintenance page'

    def __str__(self):
        return 'Maintenance page: ' + ('ON' if self.is_on else 'off')

    @classmethod
    def current(cls):
        return cls.objects.filter(pk=1).first()
