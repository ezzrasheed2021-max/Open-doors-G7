
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.utils import timezone
from django.contrib.auth.models import User
from django.contrib.auth import authenticate
from django.contrib.auth.hashers import check_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from rest_framework import generics, status, serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.authtoken.models import Token

from .serializers import (
    RegisterSerializer,
    LoginSerializer,
    JobSerializer,
    ApplicationSerializer,
    CompanyApplicationSerializer,
    GraduateProfileSerializer,
    NotificationSerializer,
)

from .permissions import IsGraduate, IsCompany, IsAdmin

from .models import (
    Profile,
    GraduateProfile,
    CompanyProfile,
    Job,
    Application,
    UserSubscription,
    Notification,
)

from .subscription_services import consume_subscription_use


# =====================================
# حساب نسبة اكتمال الملف الشخصي للخريج
# =====================================

def calculate_graduate_completion(graduate, email):

    fields = [
        (graduate.full_name, 10),
        (email, 10),
        (graduate.phone, 10),
        (graduate.address, 10),
        (graduate.university, 10),
        (graduate.major, 10),
        (graduate.educational_level, 10),
        (graduate.graduation_year, 10),
        (graduate.skills, 5),
        (graduate.bio, 5),
        (graduate.profile_image, 5),
        (graduate.resume, 5),
    ]

    return sum(
        weight
        for value, weight in fields
        if value not in [None, '']
    )


# =====================================
# تسجيل حساب جديد + إشعار المدير
# =====================================

class RegisterView(generics.CreateAPIView):

    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]

    def perform_create(self, serializer):

        new_user = serializer.save()

        admins = User.objects.filter(
            is_superuser=True,
            is_active=True
        )

        Notification.objects.bulk_create([
            Notification(
                recipient=admin,
                actor=new_user,
                title='حساب جديد',
                message=f'تم تسجيل حساب جديد باسم {new_user.username}.',
                notification_type='new_account',
                related_url='The-Platform.html'
            )
            for admin in admins
        ])


# =====================================
# تسجيل الدخول
# =====================================

class LoginView(generics.GenericAPIView):

    serializer_class = LoginSerializer
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        return Response(
            serializer.validated_data,
            status=status.HTTP_200_OK
        )


# =====================================
# بيانات المستخدم الحالي
# المدير أو الخريج أو الشركة
# =====================================

class MyProfileView(generics.GenericAPIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        user = request.user

        if user.is_superuser:

            return Response({
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'user_type': 'admin',
                'is_admin': True,
                'is_superuser': user.is_superuser,
                'is_staff': user.is_staff,
            })

        profile = getattr(user, 'profile', None)

        if profile is None:
            return Response(
                {'message': 'لا يوجد ملف شخصي مرتبط بهذا الحساب.'},
                status=status.HTTP_404_NOT_FOUND
            )

        data = {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'user_type': profile.user_type,
        }

        if profile.user_type == 'graduate':

            graduate = getattr(profile, 'graduate_details', None)

            if graduate is None:
                return Response(
                    {'message': 'ملف بيانات الخريج غير مكتمل.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            completion = calculate_graduate_completion(
                graduate,
                user.email
            )

            serializer = GraduateProfileSerializer(
                graduate,
                context={'request': request}
            )

            data.update(serializer.data)

            data.update({
                'email': user.email,
                'profile_completion': completion,
            })

        elif profile.user_type == 'company':

            company = getattr(profile, 'company_details', None)

            if company is None:
                return Response(
                    {'message': 'ملف بيانات الشركة غير مكتمل.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            data.update({
                'company_name': company.company_name,
                'industry': company.industry,
                'website': company.website,
                'address': company.address,
                'description': company.description,
                'contact_phone': company.contact_phone,
            })

        else:
            return Response(
                {'message': 'نوع الحساب غير معروف.'},
                status=status.HTTP_403_FORBIDDEN
            )

        return Response(data)


# =====================================
# اشتراك المستخدم ورصيد الاستخدامات
# =====================================

class MySubscriptionView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        user = request.user

        if user.is_superuser:
            return Response(
                {
                    'has_subscription': False,
                    'message': 'حساب المدير لا يحتاج إلى اشتراك أفراد.',
                    'remaining_uses': 0
                },
                status=status.HTTP_403_FORBIDDEN
            )

        profile = getattr(user, 'profile', None)

        if profile is None:
            return Response(
                {'message': 'لا يوجد ملف شخصي مرتبط بهذا الحساب.'},
                status=status.HTTP_403_FORBIDDEN
            )

        now = timezone.now()

        subscriptions = UserSubscription.objects.filter(
            profile=profile,
            plan__user_type=profile.user_type
        ).select_related('plan')

        subscription = subscriptions.filter(
            status='active',
            remaining_uses__gt=0
        ).filter(
            Q(ends_at__isnull=True) | Q(ends_at__gt=now)
        ).order_by('created_at').first()

        if subscription is None:
            subscription = subscriptions.order_by(
                '-created_at'
            ).first()

        if subscription is None:
            return Response({
                'has_subscription': False,
                'message': 'لا يوجد اشتراك مرتبط بحسابك.',
                'remaining_uses': 0
            })

        if (
            subscription.status == 'active'
            and subscription.ends_at
            and subscription.ends_at <= now
        ):
            subscription.status = 'expired'
            subscription.save(update_fields=['status'])

        return Response({
            'has_subscription': True,
            'plan_name': subscription.plan.name,
            'plan_type': subscription.plan.plan_type,
            'user_type': subscription.plan.user_type,
            'usage_limit': subscription.plan.usage_limit,
            'remaining_uses': subscription.remaining_uses,
            'status': subscription.status,
            'starts_at': subscription.starts_at,
            'ends_at': subscription.ends_at,
        })


# =====================================
# تسجيل الخروج
# =====================================

class LogoutView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):

        if request.auth is not None:
            request.auth.delete()

        return Response(
            {'message': 'تم تسجيل الخروج بنجاح.'},
            status=status.HTTP_200_OK
        )


# =====================================
# تعديل الملف الشخصي للخريج
# البيانات + البريد الإلكتروني + الملفات
# =====================================

class GraduateProfileUpdateView(APIView):

    permission_classes = [IsAuthenticated, IsGraduate]

    parser_classes = [
        MultiPartParser,
        FormParser,
        JSONParser,
    ]

    def put(self, request):

        graduate = getattr(
            request.user.profile,
            'graduate_details',
            None
        )

        if graduate is None:
            return Response(
                {'message': 'ملف بيانات الخريج غير موجود.'},
                status=status.HTTP_404_NOT_FOUND
            )

        user = request.user
        email = request.data.get('email')

        if email is not None:

            email = str(email).strip()

            if not email:
                return Response(
                    {'message': 'البريد الإلكتروني لا يمكن أن يكون فارغاً.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            try:
                email = serializers.EmailField().run_validation(email)
            except serializers.ValidationError:
                return Response(
                    {
                        'message': (
                            'صيغة البريد الإلكتروني غير صحيحة. '
                            'يرجى إدخال بريد إلكتروني صالح.'
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            if User.objects.filter(
                email__iexact=email
            ).exclude(id=user.id).exists():
                return Response(
                    {'message': 'البريد الإلكتروني مستخدم بالفعل.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

        year = request.data.get('graduation_year')

        if year in [None, '']:
            return Response(
                {'message': 'سنة التخرج حقل إجباري.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            year = int(year)
        except (ValueError, TypeError):
            return Response(
                {'message': 'سنة التخرج يجب أن تكون رقماً صحيحاً.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if year < 1950 or year > 2100:
            return Response(
                {'message': 'سنة التخرج غير صحيحة.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        address = request.data.get('address')

        if address is None:
            return Response(
                {'message': 'العنوان حقل إجباري.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        address = str(address).strip()
        address_parts = address.split(' - ', 1)

        if (
            len(address_parts) != 2
            or not address_parts[0].strip()
            or not address_parts[1].strip()
        ):
            return Response(
                {
                    'message': (
                        'يرجى اختيار المنطقة وإدخال '
                        'تفاصيل العنوان.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        allowed_regions = [
            'شمال غزة',
            'غزة',
            'الوسطى',
            'خانيونس',
            'رفح',
        ]

        if address_parts[0].strip() not in allowed_regions:
            return Response(
                {'message': 'يرجى اختيار منطقة صحيحة.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        educational_level = request.data.get('educational_level')

        if educational_level is None:
            return Response(
                {'message': 'يرجى اختيار المستوى التعليمي.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        valid_levels = [
            choice[0]
            for choice in GraduateProfile.EDUCATIONAL_LEVELS
        ]

        if educational_level not in valid_levels:
            return Response(
                {'message': 'المستوى التعليمي المحدد غير صحيح.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        serializer = GraduateProfileSerializer(
            graduate,
            data=request.data,
            partial=True,
            context={'request': request}
        )

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            with transaction.atomic():

                serializer.save(
                    graduation_year=year,
                    address=address,
                    educational_level=educational_level
                )

                if email is not None:
                    user.email = email
                    user.save(update_fields=['email'])

        except Exception as error:
            return Response(
                {
                    'message': 'حدث خطأ أثناء تحديث الملف الشخصي.',
                    'errors': str(error),
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        graduate.refresh_from_db()
        user.refresh_from_db()

        completion = calculate_graduate_completion(
            graduate,
            user.email
        )

        updated_serializer = GraduateProfileSerializer(
            graduate,
            context={'request': request}
        )

        return Response(
            {
                'message': 'تم تحديث بيانات الخريج بنجاح.',
                'email': user.email,
                'profile_completion': completion,
                'profile': updated_serializer.data,
            },
            status=status.HTTP_200_OK
        )


# =====================================
# تغيير كلمة المرور للخريج أو الشركة
# =====================================

class ChangePasswordView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):

        old_password = request.data.get('old_password')
        new_password = request.data.get('new_password')
        confirm_password = request.data.get('confirm_password')

        if not old_password or not new_password or not confirm_password:
            return Response(
                {'message': 'يرجى إدخال جميع حقول كلمة المرور.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        user = request.user

        if not check_password(old_password, user.password):
            return Response(
                {'message': 'كلمة المرور الحالية غير صحيحة.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if new_password != confirm_password:
            return Response(
                {'message': 'كلمة المرور الجديدة وتأكيدها غير متطابقين.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if old_password == new_password:
            return Response(
                {'message': 'يجب اختيار كلمة مرور جديدة مختلفة عن الحالية.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            validate_password(new_password, user=user)
        except ValidationError as error:
            return Response(
                {'message': error.messages},
                status=status.HTTP_400_BAD_REQUEST
            )

        user.set_password(new_password)
        user.save(update_fields=['password'])

        Token.objects.filter(user=user).delete()
        new_token = Token.objects.create(user=user)

        return Response(
            {
                'message': 'تم تغيير كلمة المرور بنجاح.',
                'token': new_token.key,
            },
            status=status.HTTP_200_OK
        )


# =====================================
# تعديل الملف الشخصي للشركة
# =====================================

class CompanyProfileUpdateView(APIView):

    permission_classes = [IsAuthenticated, IsCompany]

    def put(self, request):

        company = request.user.profile.company_details

        fields = [
            'company_name',
            'industry',
            'website',
            'address',
            'description',
            'contact_phone',
        ]

        for field in fields:
            if field in request.data:

                value = request.data[field]

                if isinstance(value, str):
                    value = value.strip()

                setattr(company, field, value)

        company.save()

        return Response({
            'message': 'تم تحديث بيانات الشركة بنجاح.'
        })


# =====================================
# نشر وظيفة جديدة مع التحقق من الاشتراك
# وإشعار المديرين
# =====================================

class JobCreateView(APIView):

    permission_classes = [IsAuthenticated, IsCompany]

    def post(self, request):

        if not request.user.is_active:
            return Response(
                {
                    'message': (
                        'حساب الشركة معطّل، '
                        'لا يمكنك نشر وظائف جديدة.'
                    )
                },
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = JobSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():

            subscription = consume_subscription_use(
                request.user.profile
            )

            if subscription is None:
                return Response(
                    {
                        'message': (
                            'لا يوجد لديك اشتراك نشط أو رصيد كافٍ. '
                            'يرجى شراء باقة أو تجديد الاشتراك.'
                        )
                    },
                    status=status.HTTP_403_FORBIDDEN
                )

            job = serializer.save(
                company=request.user.profile.company_details
            )

            admins = User.objects.filter(
                is_superuser=True,
                is_active=True
            )

            Notification.objects.bulk_create([
                Notification(
                    recipient=admin,
                    actor=request.user,
                    title='وظيفة جديدة',
                    message=(
                        f'قامت شركة {job.company.company_name} '
                        f'بنشر وظيفة جديدة بعنوان {job.title}.'
                    ),
                    notification_type='new_job',
                    related_url='The-Platform.html'
                )
                for admin in admins
            ])

        return Response(
            {
                'message': 'تم نشر فرصة العمل بنجاح.',
                'job': JobSerializer(job).data,
                'remaining_uses': subscription.remaining_uses,
            },
            status=status.HTTP_201_CREATED
        )


# =====================================
# عرض الوظائف الحقيقية النشطة
# =====================================

class JobListView(generics.ListAPIView):

    serializer_class = JobSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):

        return Job.objects.filter(
            is_active=True,
            is_test=False,
            company__profile__user__is_active=True
        ).select_related(
            'company',
            'company__profile',
            'company__profile__user'
        ).order_by('-created_at')


# =====================================
# عرض وظائف الشركة الحالية فقط
# =====================================

class MyJobsView(generics.ListAPIView):

    serializer_class = JobSerializer
    permission_classes = [IsAuthenticated, IsCompany]

    def get_queryset(self):

        if not self.request.user.is_active:
            return Job.objects.none()

        company = self.request.user.profile.company_details

        return Job.objects.filter(
            company=company
        ).order_by('-created_at')


# =====================================
# تغيير حالة الوظيفة من لوحة الشركة
# إيقاف مؤقت / إعادة تفعيل / إنهاء
# =====================================

class CompanyJobStatusView(APIView):

    permission_classes = [IsAuthenticated, IsCompany]

    def patch(self, request, job_id):

        if not request.user.is_active:
            return Response(
                {'message': 'حساب الشركة معطّل.'},
                status=status.HTTP_403_FORBIDDEN
            )

        new_status = request.data.get('status')

        if new_status not in ['active', 'paused', 'closed']:
            return Response(
                {
                    'message': (
                        'حالة الوظيفة غير صحيحة. '
                        'القيم المسموحة: active, paused, closed.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        company = request.user.profile.company_details

        job = Job.objects.filter(
            id=job_id,
            company=company,
            is_test=False
        ).first()

        if job is None:
            return Response(
                {
                    'message': (
                        'الوظيفة غير موجودة أو لا تملك '
                        'صلاحية إدارتها.'
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if job.status == 'closed' and new_status != 'closed':
            return Response(
                {
                    'message': (
                        'هذه الوظيفة انتهت ولا يمكن إعادة تفعيلها.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        job.status = new_status
        job.is_active = (new_status == 'active')

        job.save(update_fields=['status', 'is_active'])

        messages = {
            'active': 'تم إعادة تفعيل الوظيفة بنجاح.',
            'paused': 'تم إيقاف الوظيفة مؤقتًا.',
            'closed': 'تم إنهاء الوظيفة بنجاح.',
        }

        return Response(
            {
                'message': messages[new_status],
                'job_id': job.id,
                'status': job.status,
                'is_active': job.is_active,
            },
            status=status.HTTP_200_OK
        )


# =====================================
# تقديم الخريج على وظيفة
# =====================================

class JobApplyView(APIView):

    permission_classes = [IsAuthenticated, IsGraduate]

    def post(self, request):

        job_id = request.data.get('job')

        if not job_id:
            return Response(
                {'message': 'يرجى تحديد الوظيفة المراد التقديم عليها.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            with transaction.atomic():

                job = Job.objects.filter(
                    id=job_id,
                    is_active=True,
                    is_test=False,
                    company__profile__user__is_active=True
                ).select_related(
                    'company',
                    'company__profile',
                    'company__profile__user'
                ).first()

                if job is None:
                    return Response(
                        {
                            'message': (
                                'الوظيفة غير موجودة أو غير نشطة، '
                                'أو أن حساب الشركة الناشرة معطّل.'
                            )
                        },
                        status=status.HTTP_404_NOT_FOUND
                    )

                graduate = request.user.profile.graduate_details

                if Application.objects.filter(
                    graduate=graduate,
                    job=job
                ).exists():
                    return Response(
                        {'message': 'لقد تقدمت لهذه الوظيفة مسبقاً.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                subscription = consume_subscription_use(
                    request.user.profile
                )

                if subscription is None:
                    return Response(
                        {
                            'message': (
                                'لا يوجد لديك اشتراك نشط أو رصيد كافٍ. '
                                'يرجى شراء باقة أو تجديد الاشتراك.'
                            )
                        },
                        status=status.HTTP_403_FORBIDDEN
                    )

                application = Application.objects.create(
                    graduate=graduate,
                    job=job,
                    city=request.data.get('city') or '',
                    district=request.data.get('district') or '',
                    street=request.data.get('street') or '',
                    building=request.data.get('building') or '',
                    landmark=request.data.get('landmark') or '',
                    address_details=request.data.get('address_details') or '',
                    cover_letter=request.data.get('cover_letter') or '',
                )

                company_user = job.company.profile.user

                Notification.objects.create(
                    recipient=company_user,
                    actor=request.user,
                    title='طلب توظيف جديد',
                    message=(
                        f'تقدم الخريج {graduate.full_name} '
                        f'على وظيفة {job.title}.'
                    ),
                    notification_type='application',
                    related_url='Order-Management.html'
                )

        except IntegrityError:
            return Response(
                {'message': 'لقد تقدمت لهذه الوظيفة مسبقاً.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            {
                'message': 'تم تقديم طلبك بنجاح.',
                'application': ApplicationSerializer(application).data,
                'remaining_uses': subscription.remaining_uses,
            },
            status=status.HTTP_201_CREATED
        )


# =====================================
# عرض طلبات التوظيف الخاصة بالخريج
# =====================================

class MyApplicationsView(generics.ListAPIView):

    serializer_class = ApplicationSerializer
    permission_classes = [IsAuthenticated, IsGraduate]

    def get_queryset(self):

        return Application.objects.filter(
            graduate=self.request.user.profile.graduate_details
        ).select_related(
            'job',
            'graduate'
        ).order_by('-applied_at')


# =====================================
# عرض جميع المتقدمين على وظائف الشركة
# بما فيها الوظائف المتوقفة والمنتهية
# =====================================

class CompanyApplicationsView(generics.ListAPIView):

    serializer_class = CompanyApplicationSerializer
    permission_classes = [IsAuthenticated, IsCompany]

    def get_queryset(self):

        user = self.request.user

        if not user.is_active:
            return Application.objects.none()

        company_profile = getattr(
            user.profile,
            'company_details',
            None
        )

        if company_profile is None:
            return Application.objects.none()

        return Application.objects.filter(
            job__company=company_profile
        ).select_related(
            'graduate',
            'graduate__profile',
            'graduate__profile__user',
            'job',
            'job__company'
        ).order_by('-applied_at')


# =====================================
# قبول أو رفض طلب التوظيف من الشركة
# =====================================

class UpdateApplicationStatusView(APIView):

    permission_classes = [IsAuthenticated, IsCompany]

    def patch(self, request, application_id):

        if not request.user.is_active:
            return Response(
                {
                    'message': (
                        'حساب الشركة معطّل ولا يمكنك إدارة طلبات التوظيف.'
                    )
                },
                status=status.HTTP_403_FORBIDDEN
            )

        new_status = request.data.get('status')

        if new_status not in ['accepted', 'rejected']:
            return Response(
                {'message': 'حالة الطلب غير صحيحة.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        application = Application.objects.filter(
            id=application_id,
            job__company=request.user.profile.company_details
        ).select_related(
            'graduate',
            'graduate__profile',
            'graduate__profile__user',
            'job'
        ).first()

        if application is None:
            return Response(
                {'message': 'طلب التوظيف غير موجود.'},
                status=status.HTTP_404_NOT_FOUND
            )

        old_status = application.status

        application.status = new_status
        application.save(update_fields=['status'])

        if old_status != new_status:

            graduate_user = application.graduate.profile.user

            company_name = (
                request.user.profile.company_details.company_name
            )

            if new_status == 'accepted':
                title = 'تم قبول طلب التوظيف'
                message = (
                    f'تهانينا! قامت شركة {company_name} '
                    f'بقبول طلبك لوظيفة {application.job.title}.'
                )
            else:
                title = 'تحديث طلب التوظيف'
                message = (
                    f'قامت شركة {company_name} '
                    f'برفض طلبك لوظيفة {application.job.title}.'
                )

            Notification.objects.create(
                recipient=graduate_user,
                actor=request.user,
                title=title,
                message=message,
                notification_type='application_status',
                related_url='Graduated_panel.html'
            )

        return Response(
            {
                'message': 'تم تحديث حالة طلب التوظيف بنجاح.',
                'application_id': application.id,
                'status': application.status,
                'application': CompanyApplicationSerializer(
                    application
                ).data,
            },
            status=status.HTTP_200_OK
        )


# =====================================
# إحصائيات لوحة إدارة المنصة
# =====================================

class AdminDashboardStatsView(APIView):

    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):

        now = timezone.now()

        real_jobs = Job.objects.filter(is_test=False)

        total_users = Profile.objects.count()

        graduates_count = Profile.objects.filter(
            user_type='graduate'
        ).count()

        companies_count = Profile.objects.filter(
            user_type='company'
        ).count()

        total_jobs = real_jobs.count()
        active_jobs = real_jobs.filter(is_active=True).count()

        total_applications = Application.objects.filter(
            job__is_test=False
        ).count()

        total_subscriptions = UserSubscription.objects.count()

        active_subscriptions = UserSubscription.objects.filter(
            status='active',
            remaining_uses__gt=0
        ).filter(
            Q(ends_at__isnull=True) | Q(ends_at__gt=now)
        ).count()

        recent_jobs_queryset = real_jobs.select_related(
            'company'
        ).order_by('-created_at')[:5]

        recent_jobs = []

        for job in recent_jobs_queryset:
            recent_jobs.append({
                'id': job.id,
                'title': job.title,
                'company_name': job.company.company_name,
                'location': job.location,
                'job_type': job.job_type,
                'salary': job.salary,
                'currency': job.currency,
                'status': job.status,
                'is_active': job.is_active,
                'created_at': job.created_at,
            })

        return Response({
            'statistics': {
                'total_users': total_users,
                'graduates': graduates_count,
                'companies': companies_count,
                'total_jobs': total_jobs,
                'active_jobs': active_jobs,
                'total_applications': total_applications,
                'total_subscriptions': total_subscriptions,
                'active_subscriptions': active_subscriptions,
            },
            'recent_jobs': recent_jobs,
        })


# =====================================
# عرض حسابات الخريجين والشركات
# المدير فقط
# =====================================

class AdminAccountsListView(APIView):

    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):

        user_type = request.query_params.get('type', '')
        search = request.query_params.get('search', '').strip()

        accounts = Profile.objects.select_related(
            'user',
            'graduate_details',
            'company_details'
        ).exclude(
            user__is_superuser=True
        ).exclude(
            user__is_staff=True
        ).order_by('-created_at')

        if user_type in ['graduate', 'company']:
            accounts = accounts.filter(user_type=user_type)

        account_status = request.query_params.get('status', '')

        if account_status == 'active':
            accounts = accounts.filter(user__is_active=True)
        elif account_status == 'inactive':
            accounts = accounts.filter(user__is_active=False)

        if search:
            accounts = accounts.filter(
                Q(user__username__icontains=search) |
                Q(user__email__icontains=search) |
                Q(graduate_details__full_name__icontains=search) |
                Q(company_details__company_name__icontains=search)
            )

        results = []

        for profile in accounts:

            user = profile.user

            data = {
                'user_id': user.id,
                'profile_id': profile.id,
                'username': user.username,
                'email': user.email,
                'user_type': profile.user_type,
                'is_active': user.is_active,
                'created_at': profile.created_at,
            }

            if profile.user_type == 'graduate':

                graduate = getattr(profile, 'graduate_details', None)

                data.update({
                    'name': graduate.full_name if graduate else '',
                    'university': graduate.university if graduate else '',
                    'major': graduate.major if graduate else '',
                    'educational_level': (
                        graduate.educational_level if graduate else ''
                    ),
                    'phone': graduate.phone if graduate else '',
                })

            elif profile.user_type == 'company':

                company = getattr(profile, 'company_details', None)

                data.update({
                    'name': company.company_name if company else '',
                    'industry': company.industry if company else '',
                    'address': company.address if company else '',
                    'phone': company.contact_phone if company else '',
                })

            results.append(data)

        return Response({
            'count': len(results),
            'accounts': results,
        })


# =====================================
# عرض التفاصيل الكاملة لحساب شركة أو خريج
# =====================================

class AdminAccountDetailsView(APIView):

    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request, user_id):

        profile = Profile.objects.select_related(
            'user',
            'graduate_details',
            'company_details'
        ).filter(
            user_id=user_id,
            user__is_superuser=False,
            user__is_staff=False,
            user_type__in=['graduate', 'company']
        ).first()

        if profile is None:
            return Response(
                {'message': 'الحساب غير موجود.'},
                status=status.HTTP_404_NOT_FOUND
            )

        user = profile.user

        data = {
            'user_id': user.id,
            'profile_id': profile.id,
            'username': user.username,
            'email': user.email,
            'user_type': profile.user_type,
            'is_active': user.is_active,
            'created_at': profile.created_at,
        }

        if profile.user_type == 'graduate':

            graduate = getattr(profile, 'graduate_details', None)

            if graduate is None:
                return Response(
                    {'message': 'ملف بيانات الخريج غير مكتمل.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            data['profile_details'] = {
                'full_name': graduate.full_name,
                'university': graduate.university,
                'major': graduate.major,
                'educational_level': graduate.educational_level,
                'graduation_year': graduate.graduation_year,
                'phone': graduate.phone,
                'skills': graduate.skills,
                'bio': graduate.bio,
                'address': graduate.address,
                'linkedin_url': graduate.linkedin_url,
                'portfolio_url': graduate.portfolio_url,
                'profile_image': (
                    request.build_absolute_uri(graduate.profile_image.url)
                    if graduate.profile_image else None
                ),
                'resume': (
                    request.build_absolute_uri(graduate.resume.url)
                    if graduate.resume else None
                ),
            }

            applications = Application.objects.filter(
                graduate=graduate
            ).select_related(
                'job',
                'job__company'
            ).order_by('-applied_at')

            applications_data = []

            for application in applications:

                job = application.job

                applications_data.append({
                    'application_id': application.id,
                    'status': application.status,
                    'applied_at': application.applied_at,
                    'city': application.city,
                    'district': application.district,
                    'street': application.street,
                    'building': application.building,
                    'landmark': application.landmark,
                    'address_details': application.address_details,
                    'cover_letter': application.cover_letter,
                    'job': {
                        'id': job.id,
                        'title': job.title,
                        'company_name': job.company.company_name,
                        'location': job.location,
                        'job_type': job.job_type,
                        'salary': job.salary,
                        'currency': job.currency,
                        'status': job.status,
                        'is_active': job.is_active,
                        'created_at': job.created_at,
                    }
                })

            data['applications'] = applications_data
            data['applications_count'] = len(applications_data)

        elif profile.user_type == 'company':

            company = getattr(profile, 'company_details', None)

            if company is None:
                return Response(
                    {'message': 'ملف بيانات الشركة غير مكتمل.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            data['profile_details'] = {
                'company_name': company.company_name,
                'industry': company.industry,
                'website': company.website,
                'address': company.address,
                'description': company.description,
                'contact_phone': company.contact_phone,
            }

            jobs = Job.objects.filter(
                company=company
            ).order_by('-created_at')

            jobs_data = []

            for job in jobs:
                jobs_data.append({
                    'id': job.id,
                    'title': job.title,
                    'description': job.description,
                    'requirements': job.requirements,
                    'location': job.location,
                    'job_type': job.job_type,
                    'salary': job.salary,
                    'currency': job.currency,
                    'status': job.status,
                    'is_active': job.is_active,
                    'is_test': job.is_test,
                    'created_at': job.created_at,
                })

            data['jobs'] = jobs_data
            data['jobs_count'] = len(jobs_data)

        return Response(data, status=status.HTTP_200_OK)


# =====================================
# تعديل بيانات حساب خريج أو شركة
# =====================================

class AdminAccountUpdateView(APIView):

    permission_classes = [IsAuthenticated, IsAdmin]

    def patch(self, request, user_id):

        profile = Profile.objects.select_related(
            'user',
            'graduate_details',
            'company_details'
        ).filter(
            user_id=user_id,
            user__is_superuser=False,
            user__is_staff=False,
            user_type__in=['graduate', 'company']
        ).first()

        if profile is None:
            return Response(
                {'message': 'الحساب غير موجود أو لا يمكن تعديله.'},
                status=status.HTTP_404_NOT_FOUND
            )

        user = profile.user

        email = request.data.get('email')
        username = request.data.get('username')

        if email is not None:

            email = str(email).strip()

            if not email:
                return Response(
                    {'message': 'البريد الإلكتروني لا يمكن أن يكون فارغاً.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            try:
                email = serializers.EmailField().run_validation(email)
            except serializers.ValidationError:
                return Response(
                    {'message': 'صيغة البريد الإلكتروني غير صحيحة.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if User.objects.filter(
                email__iexact=email
            ).exclude(id=user.id).exists():
                return Response(
                    {'message': 'البريد الإلكتروني مستخدم بالفعل.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            user.email = email

        if username is not None:

            username = str(username).strip()

            if not username:
                return Response(
                    {'message': 'اسم المستخدم لا يمكن أن يكون فارغاً.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if User.objects.filter(
                username__iexact=username
            ).exclude(id=user.id).exists():
                return Response(
                    {'message': 'اسم المستخدم مستخدم بالفعل.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            user.username = username

        if profile.user_type == 'graduate':

            graduate = getattr(profile, 'graduate_details', None)

            if graduate is None:
                return Response(
                    {'message': 'ملف بيانات الخريج غير مكتمل.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            fields = [
                'full_name',
                'university',
                'major',
                'educational_level',
                'graduation_year',
                'phone',
                'skills',
                'bio',
                'address',
                'linkedin_url',
                'portfolio_url',
            ]

            for field in fields:
                if field in request.data:
                    setattr(graduate, field, request.data[field])

            try:
                graduate.save()
            except ValidationError as error:
                return Response(
                    {'message': error.messages},
                    status=status.HTTP_400_BAD_REQUEST
                )

        elif profile.user_type == 'company':

            company = getattr(profile, 'company_details', None)

            if company is None:
                return Response(
                    {'message': 'ملف بيانات الشركة غير مكتمل.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            fields = [
                'company_name',
                'industry',
                'website',
                'address',
                'description',
                'contact_phone',
            ]

            for field in fields:
                if field in request.data:
                    setattr(company, field, request.data[field])

            company.save()

        user.save(update_fields=['username', 'email'])

        return Response({
            'message': 'تم تحديث بيانات الحساب بنجاح.',
            'user_id': user.id,
            'username': user.username,
            'email': user.email,
            'user_type': profile.user_type,
        }, status=status.HTTP_200_OK)


# =====================================
# تفعيل أو تعطيل حساب خريج أو شركة
# =====================================

class AdminAccountStatusView(APIView):

    permission_classes = [IsAuthenticated, IsAdmin]

    def patch(self, request, user_id):

        is_active = request.data.get('is_active')

        if not isinstance(is_active, bool):
            return Response(
                {
                    'message': 'يجب إرسال is_active بقيمة true أو false.'
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        user = User.objects.filter(
            id=user_id,
            is_superuser=False,
            is_staff=False,
            profile__user_type__in=['graduate', 'company']
        ).first()

        if user is None:
            return Response(
                {
                    'message': 'الحساب غير موجود أو لا يمكن تعديله.'
                },
                status=status.HTTP_404_NOT_FOUND
            )

        user.is_active = is_active
        user.save(update_fields=['is_active'])

        return Response({
            'message': (
                'تم تفعيل الحساب بنجاح.'
                if is_active
                else 'تم تعطيل الحساب بنجاح.'
            ),
            'user_id': user.id,
            'username': user.username,
            'is_active': user.is_active,
        }, status=status.HTTP_200_OK)


# =====================================
# إدارة الوظائف من لوحة المدير
# =====================================

class AdminJobsListView(APIView):

    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):

        jobs = Job.objects.select_related(
            'company',
            'company__profile',
            'company__profile__user'
        ).order_by('-created_at')

        data = []

        for job in jobs:
            data.append({
                'id': job.id,
                'title': job.title,
                'category': job.category,
                'description': job.description,
                'location': job.location,
                'job_type': job.job_type,
                'salary': job.salary,
                'currency': job.currency,
                'status': job.status,
                'is_active': job.is_active,
                'is_test': job.is_test,
                'created_at': job.created_at,
                'company_name': job.company.company_name,
                'company_username': job.company.profile.user.username,
                'company_is_active': job.company.profile.user.is_active,
            })

        return Response(data, status=status.HTTP_200_OK)


# =====================================
# تفعيل أو تعطيل وظيفة من لوحة المدير
# =====================================

class AdminJobStatusView(APIView):

    permission_classes = [IsAuthenticated, IsAdmin]

    def patch(self, request, job_id):

        is_active = request.data.get('is_active')

        if not isinstance(is_active, bool):
            return Response(
                {'detail': 'يجب إرسال حالة الوظيفة بشكل صحيح.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        job = Job.objects.filter(id=job_id).first()

        if job is None:
            return Response(
                {'detail': 'الوظيفة غير موجودة.'},
                status=status.HTTP_404_NOT_FOUND
            )

        if job.status == 'closed' and is_active:
            return Response(
                {'detail': 'لا يمكن تفعيل وظيفة منتهية.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if is_active:
            job.status = 'active'
            job.is_active = True
        else:
            if job.status != 'closed':
                job.status = 'paused'

            job.is_active = False

        job.save(update_fields=['status', 'is_active'])

        return Response({
            'detail': 'تم تحديث حالة الوظيفة بنجاح.',
            'job_id': job.id,
            'status': job.status,
            'is_active': job.is_active
        }, status=status.HTTP_200_OK)


# =====================================
# جلب إشعارات المستخدم الحالي
# الخريج أو الشركة أو المدير
# =====================================

class NotificationListView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        notifications = Notification.objects.filter(
            recipient=request.user
        ).select_related(
            'actor'
        ).order_by('-created_at')

        unread_count = notifications.filter(
            is_read=False
        ).count()

        serializer = NotificationSerializer(
            notifications,
            many=True,
            context={'request': request}
        )

        return Response({
            'count': notifications.count(),
            'unread_count': unread_count,
            'notifications': serializer.data,
        }, status=status.HTTP_200_OK)


# =====================================
# تعليم إشعار واحد كمقروء
# =====================================

class NotificationMarkReadView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, notification_id):

        notification = Notification.objects.filter(
            id=notification_id,
            recipient=request.user
        ).first()

        if notification is None:
            return Response(
                {'message': 'الإشعار غير موجود.'},
                status=status.HTTP_404_NOT_FOUND
            )

        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=['is_read'])

        return Response({
            'message': 'تم تعليم الإشعار كمقروء.',
            'notification_id': notification.id,
            'is_read': notification.is_read,
        }, status=status.HTTP_200_OK)


# =====================================
# تعليم جميع إشعارات المستخدم كمقروءة
# =====================================

class NotificationMarkAllReadView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):

        updated_count = Notification.objects.filter(
            recipient=request.user,
            is_read=False
        ).update(is_read=True)

        return Response({
            'message': 'تم تعليم جميع الإشعارات كمقروءة.',
            'updated_count': updated_count,
            'unread_count': 0,
        }, status=status.HTTP_200_OK)
