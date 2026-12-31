
from django.contrib import admin
from .models import (
    Profile,
    GraduateProfile,
    CompanyProfile,
    SubscriptionPlan,
    UserSubscription,
    Application,
)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'user_type', 'created_at')
    list_filter = ('user_type',)
    search_fields = ('user__username',)


@admin.register(GraduateProfile)
class GraduateProfileAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'university', 'major', 'graduation_year')
    search_fields = ('full_name', 'university', 'major')


@admin.register(CompanyProfile)
class CompanyProfileAdmin(admin.ModelAdmin):
    list_display = ('company_name', 'industry')
    search_fields = ('company_name', 'industry')


@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'user_type',
        'plan_type',
        'price',
        'currency',
        'usage_limit',
        'is_active',
    )
    list_filter = ('user_type', 'plan_type', 'is_active')
    search_fields = ('name',)


@admin.register(UserSubscription)
class UserSubscriptionAdmin(admin.ModelAdmin):
    list_display = (
        'profile',
        'plan',
        'remaining_uses',
        'starts_at',
        'ends_at',
        'status',
    )
    list_filter = ('status', 'plan__user_type', 'plan__plan_type')
    search_fields = ('profile__user__username', 'plan__name')


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ('graduate', 'job', 'status', 'applied_at')
    list_filter = ('status', 'applied_at')
    search_fields = ('graduate__full_name', 'job__title')
