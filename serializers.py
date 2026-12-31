
import re

from django.contrib.auth.models import User
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone

from rest_framework import serializers
from rest_framework.authtoken.models import Token

from .models import (
    Profile,
    GraduateProfile,
    CompanyProfile,
    Job,
    Application,
    SubscriptionPlan,
    UserSubscription,
    Notification,
)


# =====================================
# محول بيانات ملف الخريج
# =====================================

class GraduateProfileSerializer(serializers.ModelSerializer):

    email = serializers.EmailField(
        source='profile.user.email',
        read_only=True
    )

    profile_image = serializers.FileField(
        required=False,
        allow_null=True
    )

    resume = serializers.FileField(
        required=False,
        allow_null=True
    )

    class Meta:
        model = GraduateProfile

        fields = [
            'id',
            'full_name',
            'email',
            'phone',
            'address',
            'university',
            'major',
            'educational_level',
            'graduation_year',
            'skills',
            'bio',
            'profile_image',
            'resume',
            'linkedin_url',
            'portfolio_url',
        ]

        read_only_fields = [
            'id',
            'email',
        ]

    def validate_phone(self, value):

        value = value.strip().replace(' ', '').replace('-', '')

        patterns = [
            r'^\+9705[69]\d{7}$',
            r'^\+9725[0-9]\d{7}$',
        ]

        if not any(re.fullmatch(pattern, value) for pattern in patterns):
            raise serializers.ValidationError(
                'رقم الهاتف غير صحيح. اختر +970 أو +972 '
                'وأدخل رقمًا محليًا من 9 أرقام.'
            )

        return value

    def validate_educational_level(self, value):

        valid_levels = [
            choice[0]
            for choice in GraduateProfile.EDUCATIONAL_LEVELS
        ]

        if value not in valid_levels:
            raise serializers.ValidationError(
                'يرجى اختيار مستوى تعليمي صحيح.'
            )

        return value

    def validate_graduation_year(self, value):

        if value is None:
            raise serializers.ValidationError(
                'سنة التخرج حقل إجباري.'
            )

        if not (1900 <= value <= 2100):
            raise serializers.ValidationError(
                'يرجى إدخال سنة تخرج صحيحة.'
            )

        return value


# =====================================
# تسجيل حساب جديد (خريج أو شركة فقط)
# =====================================

class RegisterSerializer(serializers.Serializer):

    username = serializers.RegexField(
        regex=r'^[A-Za-z][A-Za-z0-9_]{2,49}$',
        max_length=50,
        error_messages={
            'invalid': (
                'اسم المستخدم يجب أن يبدأ بحرف إنجليزي، '
                'ويتكون من أحرف إنجليزية وأرقام وشرطة سفلية فقط، '
                'وبطول من 3 إلى 50 حرفًا.'
            ),
            'max_length': 'اسم المستخدم يجب ألا يتجاوز 50 حرفًا.',
        }
    )

    email = serializers.EmailField()

    password = serializers.CharField(
        write_only=True,
        validators=[validate_password]
    )

    user_type = serializers.ChoiceField(
        choices=Profile.USER_TYPES
    )

    full_name = serializers.CharField(required=False)
    university = serializers.CharField(required=False)
    major = serializers.CharField(required=False)

    graduation_year = serializers.IntegerField(
        required=False,
        allow_null=True
    )

    phone = serializers.CharField(
        required=False,
        allow_blank=True
    )

    skills = serializers.CharField(
        required=False,
        allow_blank=True
    )

    bio = serializers.CharField(
        required=False,
        allow_blank=True
    )

    company_name = serializers.CharField(required=False)
    industry = serializers.CharField(required=False)

    website = serializers.URLField(
        required=False,
        allow_blank=True
    )

    address = serializers.CharField(
        required=False,
        allow_blank=True
    )

    description = serializers.CharField(
        required=False,
        allow_blank=True
    )

    contact_phone = serializers.CharField(
        required=False,
        allow_blank=True
    )

    def validate_username(self, value):

        value = value.strip()

        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError(
                'اسم المستخدم مستخدم بالفعل.'
            )

        return value

    def validate(self, attrs):

        if User.objects.filter(
            email__iexact=attrs['email']
        ).exists():
            raise serializers.ValidationError({
                'email': 'البريد الإلكتروني مستخدم بالفعل.'
            })

        if attrs['user_type'] == 'graduate':
            required_fields = [
                'full_name',
                'university',
                'major',
            ]
        else:
            required_fields = [
                'company_name',
                'industry',
            ]

        for field in required_fields:
            if not attrs.get(field):
                raise serializers.ValidationError({
                    field: 'هذا الحقل مطلوب.'
                })

        return attrs

    @transaction.atomic
    def create(self, validated_data):

        user_type = validated_data['user_type']

        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password']
        )

        profile = Profile.objects.create(
            user=user,
            user_type=user_type
        )

        if user_type == 'graduate':

            GraduateProfile.objects.create(
                profile=profile,
                full_name=validated_data['full_name'],
                university=validated_data['university'],
                major=validated_data['major'],
                graduation_year=validated_data.get('graduation_year'),
                phone=validated_data.get('phone', ''),
                skills=validated_data.get('skills', ''),
                bio=validated_data.get('bio', '')
            )

        else:

            CompanyProfile.objects.create(
                profile=profile,
                company_name=validated_data['company_name'],
                industry=validated_data['industry'],
                website=validated_data.get('website', ''),
                address=validated_data.get('address', ''),
                description=validated_data.get('description', ''),
                contact_phone=validated_data.get('contact_phone', '')
            )

        free_plan_name = (
            "الباقة التجريبية المجانية للخريجين"
            if user_type == 'graduate'
            else "الباقة التجريبية المجانية للشركات"
        )

        free_plan = SubscriptionPlan.objects.get(
            name=free_plan_name,
            user_type=user_type,
            plan_type='individual',
            price=0,
            is_active=True
        )

        UserSubscription.objects.create(
            profile=profile,
            plan=free_plan,
            remaining_uses=5,
            starts_at=timezone.now(),
            ends_at=None,
            status='active'
        )

        return user

    def to_representation(self, instance):

        subscription = instance.profile.subscriptions.filter(
            status='active'
        ).order_by('-created_at').first()

        return {
            'id': instance.id,
            'username': instance.username,
            'email': instance.email,
            'user_type': instance.profile.user_type,
            'free_uses': (
                subscription.remaining_uses
                if subscription else 0
            ),
            'message': 'تم إنشاء الحساب بنجاح.'
        }


# =====================================
# تسجيل الدخول
# =====================================

class LoginSerializer(serializers.Serializer):

    username = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):

        username = attrs.get('username')
        password = attrs.get('password')

        user = authenticate(
            username=username,
            password=password
        )

        if not user:
            raise serializers.ValidationError(
                'اسم المستخدم أو كلمة المرور غير صحيحة.'
            )

        if not user.is_active:
            raise serializers.ValidationError(
                'هذا الحساب غير نشط.'
            )

        if user.is_superuser:
            user_type = 'admin'
        else:

            profile = getattr(user, 'profile', None)

            if profile is None:
                raise serializers.ValidationError(
                    'لا يوجد ملف شخصي مرتبط بهذا الحساب.'
                )

            user_type = profile.user_type

            if user_type not in ['graduate', 'company']:
                raise serializers.ValidationError(
                    'نوع الحساب غير صالح.'
                )

        token, created = Token.objects.get_or_create(
            user=user
        )

        return {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'user_type': user_type,
            'token': token.key,
            'message': 'تم تسجيل الدخول بنجاح.'
        }

# =====================================
# محول بيانات فرص العمل
# =====================================

class JobSerializer(serializers.ModelSerializer):

    company = serializers.CharField(
        source='company.company_name',
        read_only=True
    )

    currency = serializers.ChoiceField(
        choices=Job.CURRENCY_CHOICES,
        required=False,
        default='USD'
    )

    status = serializers.CharField(
        read_only=True
    )

    class Meta:
        model = Job

        fields = [
            'id',
            'company',
            'title',
            'category',
            'description',
            'requirements',
            'location',
            'job_type',
            'salary',
            'currency',
            'status',
            'is_active',
            'created_at',
        ]

        read_only_fields = [
            'id',
            'company',
            'status',
            'is_active',
            'created_at',
        ]

# =====================================
# محول بيانات طلبات التقديم للخريج
# =====================================

class ApplicationSerializer(serializers.ModelSerializer):

    job_title = serializers.CharField(
        source='job.title',
        read_only=True
    )

    class Meta:
        model = Application

        fields = [
            'id',
            'job',
            'job_title',
            'city',
            'district',
            'street',
            'building',
            'landmark',
            'address_details',
            'cover_letter',
            'status',
            'applied_at',
        ]

        read_only_fields = [
            'id',
            'status',
            'applied_at',
        ]


# =====================================
# محول طلبات التوظيف للشركات
# =====================================

class CompanyApplicationSerializer(serializers.ModelSerializer):

    graduate = GraduateProfileSerializer(
        read_only=True
    )

    job_title = serializers.CharField(
        source='job.title',
        read_only=True
    )

    class Meta:
        model = Application

        fields = [
            'id',
            'graduate',
            'job',
            'job_title',
            'city',
            'district',
            'street',
            'building',
            'landmark',
            'address_details',
            'cover_letter',
            'status',
            'applied_at',
        ]

        read_only_fields = [
            'id',
            'graduate',
            'job',
            'job_title',
            'applied_at',
        ]


# =====================================
# محول بيانات الإشعارات
# =====================================

class NotificationSerializer(serializers.ModelSerializer):

    actor_username = serializers.CharField(
        source='actor.username',
        read_only=True,
        allow_null=True
    )

    class Meta:
        model = Notification

        fields = [
            'id',
            'title',
            'message',
            'notification_type',
            'related_url',
            'is_read',
            'actor_username',
            'created_at',
        ]

        read_only_fields = [
            'id',
            'title',
            'message',
            'notification_type',
            'related_url',
            'is_read',
            'actor_username',
            'created_at',
        ]
