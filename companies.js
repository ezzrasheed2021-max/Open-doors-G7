
const backdrop = document.getElementById("modalBackdrop");
const title = document.getElementById("modalTitle");
const description = document.getElementById("modalDescription");
const demoForm = document.getElementById("demoForm");
const modalClose = document.getElementById("modalClose");

function showModal(heading, message) {
    title.textContent = heading;
    description.textContent = message;
    backdrop.hidden = false;
}

function hideModal() {
    backdrop.hidden = true;
}

// أزرار الباقات
document.querySelectorAll("[data-plan]").forEach(button => {
    button.addEventListener("click", () => {
        const plan = button.dataset.plan;

        const token = localStorage.getItem("companyTestToken");

        if (!token) {
            showModal(
                "الاشتراك في " + plan,
                "يرجى تسجيل الدخول بحساب الشركة أولاً. لا تتوفر حاليًا بوابة دفع إلكتروني مفعّلة."
            );
            return;
        }

        showModal(
            "الاشتراك في " + plan,
            "تم التعرف على رمز حساب الشركة. الاشتراكات والدفع الإلكتروني من هذه الصفحة غير مفعّلين بعد."
        );
    });
});

// إغلاق النافذة
if (modalClose) {
    modalClose.addEventListener("click", hideModal);
}

if (backdrop) {
    backdrop.addEventListener("click", event => {
        if (event.target === backdrop) hideModal();
    });
}

document.addEventListener("keydown", event => {
    if (event.key === "Escape") hideModal();
});

// منع إرسال بيانات تجريبية على أنها محفوظة
if (demoForm) {
    demoForm.addEventListener("submit", event => {
        event.preventDefault();

        showModal(
            "التسجيل",
            "لإنشاء حساب شركة فعلي، انتقل إلى صفحة إنشاء الحساب. لم يتم حفظ بيانات هذا النموذج."
        );

        setTimeout(() => {
            window.location.href = "../Create-account.html";
        }, 1800);
    });
}
