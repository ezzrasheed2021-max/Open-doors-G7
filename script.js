const jobs = [
  { title: "مهندس برمجيات", company: "شركة التقنية", location: "رام الله", type: "دوام كامل", category: "تقنية" },
  { title: "مصمم تجربة مستخدم", company: "شركة المستقبل", location: "غزة", type: "دوام كامل", category: "تصميم" },
  { title: "محلل بيانات", company: "شركة رائدة", location: "عن بُعد", type: "دوام جزئي", category: "تقنية" },
  { title: "أخصائي تسويق رقمي", company: "شركة بناء", location: "رام الله", type: "دوام كامل", category: "أعمال" },
  { title: "مطور واجهات أمامية", company: "شركة ابتكار", location: "عن بُعد", type: "دوام كامل", category: "تقنية" },
  { title: "منسق مشاريع", company: "شركة آفاق", location: "غزة", type: "دوام كامل", category: "أعمال" }
];

const grid = document.getElementById("jobsGrid");
const searchInput = document.getElementById("searchInput");
const categoryFilter = document.getElementById("categoryFilter");
const locationFilter = document.getElementById("locationFilter");
const resultsCount = document.getElementById("resultsCount");
const emptyState = document.getElementById("emptyState");

function renderJobs() {
  const term = searchInput.value.trim().toLocaleLowerCase("ar");
  const category = categoryFilter.value;
  const location = locationFilter.value;

  const filtered = jobs.filter(job => {
    const searchable = `${job.title} ${job.company} ${job.location} ${job.category}`.toLocaleLowerCase("ar");
    return (!term || searchable.includes(term)) &&
      (category === "all" || job.category === category) &&
      (location === "all" || job.location === location);
  });

  resultsCount.textContent = `${filtered.length} ${filtered.length === 1 ? "فرصة متاحة" : "فرص متاحة"}`;
  grid.innerHTML = filtered.map((job, index) => `
    <article class="job-card">
      <div>
        <div class="card-top">
          <div class="job-icon" aria-hidden="true">▣</div>
          <div class="job-info">
            <h2>${job.title}</h2>
            <span class="company">${job.company}</span>
          </div>
        </div>
        <div class="job-meta">
          <span><i class="meta-dot"></i>${job.location}</span>
          <span><i class="meta-dot"></i>${job.type}</span>
        </div>
      </div>
      <div class="card-bottom">
        <span class="category-tag">${job.category}</span>
        <button class="details-btn" type="button" data-job="${index}">عرض التفاصيل</button>
      </div>
    </article>
  `).join("");

  emptyState.hidden = filtered.length !== 0;
}

[searchInput, categoryFilter, locationFilter].forEach(control => {
  control.addEventListener("input", renderJobs);
  control.addEventListener("change", renderJobs);
});

grid.addEventListener("click", event => {
  const button = event.target.closest("[data-job]");
  if (!button) return;
  const job = jobs[Number(button.dataset.job)];
  openModal("تفاصيل الوظيفة", `${job.title} لدى ${job.company} في ${job.location}. هذه بيانات تجريبية، وستُضاف صفحة التفاصيل والتقديم عند ربط قاعدة البيانات.`);
});

const modalBackdrop = document.getElementById("modalBackdrop");
const modalTitle = document.getElementById("modalTitle");
const modalDescription = document.getElementById("modalDescription");
function openModal(title, description) {
  modalTitle.textContent = title;
  modalDescription.textContent = description;
  modalBackdrop.hidden = false;
}
function closeModal() { modalBackdrop.hidden = true; }

document.getElementById("loginBtn").addEventListener("click", () => openModal("تسجيل الدخول", "أدخل بياناتك. هذه واجهة تجريبية وسيتم تفعيل تسجيل الدخول عند إنشاء الباك إند."));
document.getElementById("registerBtn").addEventListener("click", () => openModal("إنشاء حساب", "أنشئ حسابك كباحث عن عمل أو كشركة. هذه واجهة تجريبية في الوقت الحالي."));
document.getElementById("modalClose").addEventListener("click", closeModal);
modalBackdrop.addEventListener("click", event => { if (event.target === modalBackdrop) closeModal(); });
document.addEventListener("keydown", event => { if (event.key === "Escape") closeModal(); });
document.getElementById("demoForm").addEventListener("submit", event => {
  event.preventDefault();
  openModal("تم استلام البيانات التجريبية", "النموذج يعمل من ناحية الواجهة فقط. لا يتم حفظ بياناتك أو إرسالها إلى خادم.");
});

document.getElementById("menuToggle").addEventListener("click", () => {
  document.querySelector(".main-nav").classList.toggle("open");
});

renderJobs();
