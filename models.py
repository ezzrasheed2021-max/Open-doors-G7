
import os

from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator


# =====================================
# التحقق من الملفات المرفوعة
# =====================================

def validate_pdf_file(file):
    max_size = 2 * 1024 * 1024

    if file.size > max_size:
        raise ValidationError(
            'حجم ملف PDF يجب ألا يتجاوز 2 ميجابايت.'
        )

    extension = os.path.splitext(file.name)[1].lower()

    if extension != '.pdf':
        raise ValidationError(
            'يجب رفع ملف بصيغة PDF.'
        )

    current_position = file.tell()

    try:
        file.seek(0)
        signature = file.read(5)

        if signature != b'%PDF-':
            raise ValidationError(
                'الملف المرفوع ليس ملف PDF صالحًا.'
            )
    finally:
        file.seek(current_position)


def validate_profile_image(file):
    allowed_extensions = ['jpg', 'jpeg', 'png', 'webp']

    extension = os.path.splitext(file.name)[1].lower().replace('.', '')

    if extension not in allowed_extensions:
        raise ValidationError(
            'الصورة يجب أن تكون بصيغة JPG أو JPEG أو PNG أو WEBP.'
        )


# =====================================
# نموذج الملف الشخصي
# =====================================

class Profile(models.Model):

    USER_TYPES = (
        ('graduate', 'Graduate'),
        ('company', 'Company'),
    )

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile'
    )

    user_type = models.CharField(
        max_length=20,
        choices=USER_TYPES
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.user_type}"


# =====================================
# نموذج بيانات الخريج
# =====================================

class GraduateProfile(models.Model):

    EDUCATIONAL_LEVELS = [
        ('high_school', 'ثانوية عامة'),
        ('vocational_diploma', 'دبلوم مهني'),
        ('intermediate_diploma', 'دبلوم متوسط'),
        ('bachelor', 'بكالوريوس'),
        ('master', 'ماجستير'),
        ('doctorate', 'دكتوراه'),
    ]

    profile = models.OneToOneField(
        Profile,
        on_delete=models.CASCADE,
        related_name='graduate_details'
    )

    # المعلومات الشخصية
    full_name = models.CharField(max_length=150)

    phone = models.CharField(
        max_length=20,
        blank=True
    )

    address = models.CharField(
        max_length=250,
        blank=True
    )

    # المعلومات الأكاديمية
    university = models.CharField(max_length=150)

    major = models.CharField(max_length=150)

    educational_level = models.CharField(
        max_length=30,
        choices=EDUCATIONAL_LEVELS,
        blank=True,
        verbose_name='المستوى التعليمي'
    )

    graduation_year = models.PositiveSmallIntegerField(
        null=True,
        blank=True
    )

    # المهارات والنبذة الشخصية
    skills = models.TextField(blank=True)

    bio = models.TextField(blank=True)

    # الصورة الشخصية
    profile_image = models.FileField(
        upload_to='graduates/profile_images/',
        blank=True,
        null=True,
        validators=[
            FileExtensionValidator(
                allowed_extensions=['jpg', 'jpeg', 'png', 'webp']
            ),
            validate_profile_image
        ]
    )

    # السيرة الذاتية PDF
    resume = models.FileField(
        upload_to='graduates/resumes/',
        blank=True,
        null=True,
        validators=[
            FileExtensionValidator(
                allowed_extensions=['pdf']
            ),
            validate_pdf_file
        ]
    )

    # الروابط الاختيارية
    linkedin_url = models.URLField(
        blank=True,
        max_length=500
    )

    portfolio_url = models.URLField(
        blank=True,
        max_length=500
    )

    def clean(self):

        if self.profile_id and self.profile.user_type != 'graduate':
            raise ValidationError(
                'لا يمكن ربط ملف الخريج بحساب شركة.'
            )

    def save(self, *args, **kwargs):

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.full_name


# =====================================
# نموذج بيانات الشركة
# =====================================

class CompanyProfile(models.Model):

    profile = models.OneToOneField(
        Profile,
        on_delete=models.CASCADE,
        related_name='company_details'
    )

    company_name = models.CharField(max_length=200)
    industry = models.CharField(max_length=150)
    website = models.URLField(blank=True)
    address = models.CharField(max_length=250, blank=True)
    description = models.TextField(blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)

    def clean(self):
        if self.profile_id and self.profile.user_type != 'company':
            raise ValidationError(
                'لا يمكن ربط ملف الشركة بحساب خريج.'
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.company_name


# =====================================
# أنواع فرص العمل
# =====================================

JOB_TYPES = [
    ('full_time', 'دوام كامل'),
    ('part_time', 'دوام جزئي'),
    ('remote', 'عن بُعد'),
    ('freelance', 'عمل حر'),
    ('internship', 'تدريب'),
]


# =====================================
# المجالات الوظيفية
# =====================================

JOB_CATEGORIES = [
    ('technology', 'تقنية'),
    ('design', 'تصميم'),
    ('business', 'أعمال'),
    ('administration', 'إدارة'),
    ('education', 'تعليم'),
    ('healthcare', 'صحة'),
    ('other', 'أخرى'),
]


# =====================================
# نموذج فرص العمل
# =====================================

class Job(models.Model):

    JOB_STATUS_CHOICES = [
        ('active', 'يستقبل طلبات التوظيف'),
        ('paused', 'متوقف مؤقتًا'),
        ('closed', 'انتهى التوظيف'),
    ]

    CURRENCY_CHOICES = [
        ('USD', 'دولار أمريكي ($)'),
        ('ILS', 'شيكل إسرائيلي (₪)'),
        ('JOD', 'دينار أردني (د.أ)'),
        ('EUR', 'يورو (€)'),
    ]

    company = models.ForeignKey(
        CompanyProfile,
        on_delete=models.CASCADE,
        related_name='jobs',
        verbose_name='الشركة'
    )

    title = models.CharField(
        max_length=200,
        verbose_name='المسمى الوظيفي'
    )

    category = models.CharField(
        max_length=30,
        choices=JOB_CATEGORIES,
        default='other',
        verbose_name='المجال الوظيفي'
    )

    description = models.TextField(
        verbose_name='وصف الوظيفة'
    )

    requirements = models.TextField(
        verbose_name='متطلبات الوظيفة'
    )

    location = models.CharField(
        max_length=200,
        verbose_name='مكان العمل'
    )

    job_type = models.CharField(
        max_length=20,
        choices=JOB_TYPES,
        verbose_name='نوع العمل'
    )

    salary = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        verbose_name='الراتب'
    )

    currency = models.CharField(
        max_length=10,
        choices=CURRENCY_CHOICES,
        default='USD',
        verbose_name='العملة'
    )

    status = models.CharField(
        max_length=20,
        choices=JOB_STATUS_CHOICES,
        default='active',
        verbose_name='حالة الوظيفة'
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name='الفرصة نشطة'
    )

    is_test = models.BooleanField(
        default=False,
        verbose_name='وظيفة تجريبية'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='تاريخ النشر'
    )

    def __str__(self):
        return self.title

# =====================================
# نموذج الباقات
# =====================================

class SubscriptionPlan(models.Model):

    USER_TYPES = [
        ('graduate', 'خريج'),
        ('company', 'شركة'),
    ]

    PLAN_TYPES = [
        ('individual', 'فردي'),
        ('monthly', 'شهري'),
        ('yearly', 'سنوي'),
    ]

    name = models.CharField(
        max_length=100,
        verbose_name='اسم الباقة'
    )

    user_type = models.CharField(
        max_length=20,
        choices=USER_TYPES,
        verbose_name='نوع المستخدم'
    )

    plan_type = models.CharField(
        max_length=20,
        choices=PLAN_TYPES,
        verbose_name='نوع الاشتراك'
    )

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        verbose_name='السعر'
    )

    currency = models.CharField(
        max_length=10,
        default='USD',
        verbose_name='العملة'
    )

    usage_limit = models.PositiveIntegerField(
        verbose_name='عدد الاستخدامات'
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name='الباقة متاحة'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='تاريخ الإنشاء'
    )

    def __str__(self):
        return self.name


# =====================================
# نموذج اشتراكات المستخدمين
# =====================================

class UserSubscription(models.Model):

    STATUS_CHOICES = [
        ('active', 'نشط'),
        ('expired', 'منتهي'),
        ('exhausted', 'نفد الرصيد'),
        ('cancelled', 'ملغي'),
    ]

    profile = models.ForeignKey(
        Profile,
        on_delete=models.CASCADE,
        related_name='subscriptions',
        verbose_name='المستخدم'
    )

    plan = models.ForeignKey(
        SubscriptionPlan,
        on_delete=models.PROTECT,
        related_name='subscriptions',
        verbose_name='الباقة'
    )

    remaining_uses = models.PositiveIntegerField(
        verbose_name='الاستخدامات المتبقية'
    )

    starts_at = models.DateTimeField(
        verbose_name='تاريخ البداية'
    )

    ends_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='تاريخ الانتهاء'
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='active',
        verbose_name='حالة الاشتراك'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='تاريخ إنشاء الاشتراك'
    )

    def __str__(self):
        return f'{self.profile.user.username} - {self.plan.name}'


# =====================================
# نموذج طلبات التوظيف
# =====================================

class Application(models.Model):

    STATUS_CHOICES = [
        ('pending', 'قيد المراجعة'),
        ('accepted', 'مقبول'),
        ('rejected', 'مرفوض'),
    ]

    graduate = models.ForeignKey(
        GraduateProfile,
        on_delete=models.CASCADE,
        related_name='applications',
        verbose_name='الخريج'
    )

    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE,
        related_name='applications',
        verbose_name='الوظيفة'
    )

    city = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='المدينة'
    )

    district = models.CharField(
        max_length=150,
        blank=True,
        verbose_name='الحي أو المنطقة'
    )

    street = models.CharField(
        max_length=150,
        blank=True,
        verbose_name='الشارع'
    )

    building = models.CharField(
        max_length=200,
        blank=True,
        verbose_name='المبنى أو الشقة'
    )

    landmark = models.CharField(
        max_length=200,
        blank=True,
        verbose_name='علامة مميزة'
    )

    address_details = models.TextField(
        blank=True,
        verbose_name='تفاصيل إضافية للعنوان'
    )

    cover_letter = models.TextField(
        blank=True,
        verbose_name='الرسالة التعريفية'
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='pending'
    )

    applied_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='تاريخ التقديم'
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['graduate', 'job'],
                name='unique_graduate_job_application'
            )
        ]

    def __str__(self):
        return f'{self.graduate.full_name} - {self.job.title}'

# =====================================
# نموذج الإشعارات
# =====================================

class Notification(models.Model):

    NOTIFICATION_TYPES = [
        ('application', 'طلب توظيف'),
        ('application_status', 'تحديث حالة طلب'),
        ('new_job', 'وظيفة جديدة'),
        ('new_account', 'حساب جديد'),
        ('company', 'إشعار شركة'),
        ('subscription', 'اشتراك'),
        ('admin', 'إشعار إداري'),
        ('general', 'إشعار عام'),
    ]

    # المستخدم الذي سيستقبل الإشعار
    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name='المستلم'
    )

    # المستخدم الذي تسبب في الإشعار، إن وجد
    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_notifications',
        verbose_name='صاحب الحدث'
    )

    title = models.CharField(
        max_length=200,
        verbose_name='عنوان الإشعار'
    )

    message = models.TextField(
        verbose_name='محتوى الإشعار'
    )

    notification_type = models.CharField(
        max_length=30,
        choices=NOTIFICATION_TYPES,
        default='general',
        verbose_name='نوع الإشعار'
    )

    # رابط اختياري للانتقال إلى الصفحة المرتبطة بالإشعار
    related_url = models.CharField(
        max_length=500,
        blank=True,
        verbose_name='الرابط المرتبط'
    )

    is_read = models.BooleanField(
        default=False,
        verbose_name='تمت القراءة'
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='تاريخ الإشعار'
    )

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(
                fields=['recipient', 'is_read'],
                name='notif_recipient_read_idx'
            ),
            models.Index(
                fields=['recipient', '-created_at'],
                name='notif_recipient_date_idx'
            ),
        ]

    def __str__(self):
        return f'{self.title} - {self.recipient.username}'
