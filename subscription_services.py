
from calendar import monthrange

from django.db import transaction
from django.utils import timezone

from .models import UserSubscription


def add_months(date, months):
    month_index = date.month - 1 + months
    year = date.year + month_index // 12
    month = month_index % 12 + 1

    day = min(date.day, monthrange(year, month)[1])

    return date.replace(
        year=year,
        month=month,
        day=day
    )


def activate_subscription(profile, plan):
    """
    تفعيل الاشتراك بعد التأكد من نجاح الدفع من بوابة الدفع.
    """

    if not plan.is_active:
        raise ValueError('هذه الباقة غير متاحة.')

    if profile.user_type != plan.user_type:
        raise ValueError('هذه الباقة غير مخصصة لهذا المستخدم.')

    starts_at = timezone.now()
    ends_at = None

    if plan.plan_type == 'monthly':
        ends_at = add_months(starts_at, 1)

    elif plan.plan_type == 'yearly':
        ends_at = add_months(starts_at, 12)

    return UserSubscription.objects.create(
        profile=profile,
        plan=plan,
        remaining_uses=plan.usage_limit,
        starts_at=starts_at,
        ends_at=ends_at,
        status='active',
    )


def consume_subscription_use(profile):
    """
    خصم استخدام واحد من اشتراك المستخدم.
    يعيد الاشتراك بعد الخصم، أو None عند عدم توفر رصيد.
    """

    now = timezone.now()

    with transaction.atomic():

        subscriptions = (
            UserSubscription.objects
            .select_for_update()
            .filter(
                profile=profile,
                status='active',
                remaining_uses__gt=0,
                plan__user_type=profile.user_type,
            )
            .select_related('plan')
            .order_by('created_at')
        )

        for subscription in subscriptions:

            if (
                subscription.ends_at
                and subscription.ends_at <= now
            ):
                subscription.status = 'expired'
                subscription.save(update_fields=['status'])
                continue

            subscription.remaining_uses -= 1

            if subscription.remaining_uses == 0:
                subscription.status = 'exhausted'

            subscription.save(
                update_fields=['remaining_uses', 'status']
            )

            return subscription

    return None
