"""Domain intelligence: detects the application domain from a requirement and provides
entities, roles, screens and sample data used by agents and code generators."""

import re
from dataclasses import dataclass, field


@dataclass
class DomainTemplate:
    key: str
    label: str
    keywords: list[str]
    purpose_template: str
    target_users: list[str]
    user_roles: list[str]
    user_flow: list[str]
    features: list[str] = field(default_factory=list)
    entities: list[dict] = field(default_factory=list)
    prototype_screens: list[dict] = field(default_factory=list)
    sample_data: dict = field(default_factory=dict)


HOSPITAL = DomainTemplate(
    key="hospital",
    label="Hospital Management System",
    keywords=["hospital", "patient", "doctor", "medical", "clinic", "health", "care"],
    purpose_template="digitize hospital operations including patient registration, appointment scheduling, doctor management, and medical records",
    target_users=["Patients", "Doctors", "Administrators", "Reception Staff"],
    user_roles=["Patient", "Doctor", "Administrator", "Reception"],
    user_flow=["Patient registers and logs in", "Patient books an appointment with a doctor", "Doctor manages appointments and adds medical records", "Administrator manages users and roles", "Users view medical records and history"],
    features=["Patient Registration & Login", "Doctor Listing & Search", "Appointment Booking & Scheduling", "Dashboard (Patient & Doctor)", "Medical Records Management", "Prescription Management", "User Management (Admin)"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Patient", "fields": [("name", "string"), ("email", "string"), ("phone", "string"), ("address", "string"), ("date_of_birth", "date")], "relations": [("Patient", "User")]},
        {"name": "Doctor", "fields": [("name", "string"), ("specialty", "string"), ("email", "string"), ("phone", "string")], "relations": [("Doctor", "User")]},
        {"name": "Appointment", "fields": [("patient_id", "integer"), ("doctor_id", "integer"), ("scheduled_at", "datetime"), ("status", "string"), ("notes", "text")], "relations": [("Appointment", "Patient"), ("Appointment", "Doctor")]},
        {"name": "MedicalRecord", "fields": [("patient_id", "integer"), ("doctor_id", "integer"), ("diagnosis", "text"), ("prescription", "text"), ("record_date", "datetime")], "relations": [("MedicalRecord", "Patient"), ("MedicalRecord", "Doctor")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Landing page presenting the hospital and its services", "sections": ["hero", "stats", "cards"]},
        {"name": "Login", "purpose": "Authentication for patients, doctors and admins", "sections": ["form"]},
        {"name": "Dashboard", "purpose": "Overview of appointments and activity", "sections": ["stats", "list"]},
        {"name": "Doctors", "purpose": "Doctor listing and search", "sections": ["list", "cards"]},
        {"name": "Appointments", "purpose": "Book and manage appointments", "sections": ["form", "list"]},
        {"name": "Medical Records", "purpose": "View medical records", "sections": ["list", "detail"]},
    ],
    sample_data={
        "Doctors": [
            "Dr. Sarah Chen, MD - Cardiology • 14 yrs exp (Rating 4.9/5)",
            "Dr. James Patel, MD - Orthopedic Surgery • 18 yrs exp (Rating 4.8/5)",
            "Dr. Maria Gomez, MD - Pediatrics • 11 yrs exp (Rating 4.9/5)",
            "Dr. Alan Woods, MD - Dermatology • 9 yrs exp (Rating 4.7/5)",
            "Dr. Emily Watson, MD - Neurology • 16 yrs exp (Rating 4.9/5)",
            "Dr. Michael Chang, MD - Internal Medicine • 12 yrs exp (Rating 4.8/5)",
        ],
        "Appointments": [
            "#APT-892 Sarah Malik with Dr. Chen - Cardiology (Confirmed)",
            "#APT-890 Ravi Kumar with Dr. Patel - Orthopedics (Pending)",
            "#APT-885 Ana Silva with Dr. Gomez - Pediatrics (Confirmed)",
            "#APT-871 John Doe with Dr. Woods - Dermatology (Completed)",
        ],
        "Patients": ["Sarah Malik (DOB: 1988-04-12)", "Ravi Kumar (DOB: 1992-09-24)", "Ana Silva (DOB: 1995-11-03)", "John Doe (DOB: 1980-01-15)"],
    },
)

FOOD = DomainTemplate(
    key="food",
    label="Food Delivery Platform",
    keywords=["food", "restaurant", "delivery", "menu", "cart", "dish", "meal"],
    purpose_template="let customers browse restaurants, order food, and track delivery",
    target_users=["Customers", "Restaurant Owners", "Delivery Staff"],
    user_roles=["Customer", "Restaurant Owner", "Delivery Staff"],
    user_flow=["Customer browses restaurants", "Customer selects food and adds to cart", "Customer checks out and pays", "Customer tracks the order", "Restaurant confirms and prepares the order"],
    features=["Restaurant Listing & Search", "Food Selection & Menu", "Cart Management", "Checkout & Ordering", "Order Tracking", "Restaurant Dashboard"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Restaurant", "fields": [("name", "string"), ("cuisine", "string"), ("address", "string"), ("rating", "float")], "relations": [("Restaurant", "User")]},
        {"name": "MenuItem", "fields": [("restaurant_id", "integer"), ("name", "string"), ("description", "text"), ("price", "float")], "relations": [("MenuItem", "Restaurant")]},
        {"name": "Order", "fields": [("customer_id", "integer"), ("restaurant_id", "integer"), ("status", "string"), ("total", "float"), ("created_at", "datetime")], "relations": [("Order", "User"), ("Order", "Restaurant")]},
        {"name": "OrderItem", "fields": [("order_id", "integer"), ("menu_item_id", "integer"), ("quantity", "integer")], "relations": [("OrderItem", "Order"), ("OrderItem", "MenuItem")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Restaurant listing and search", "sections": ["hero", "cards"]},
        {"name": "Login", "purpose": "Authentication", "sections": ["form"]},
        {"name": "Menu", "purpose": "Food selection for a restaurant", "sections": ["list", "form"]},
        {"name": "Cart", "purpose": "Review selected food", "sections": ["list", "form"]},
        {"name": "Checkout", "purpose": "Place the order", "sections": ["form", "detail"]},
        {"name": "Order Tracking", "purpose": "Track order status", "sections": ["list", "detail"]},
    ],
    sample_data={
        "Restaurants": [
            "Artisan Trattoria - Italian Fine Dining • 4.9 (450 reviews)",
            "Tokyo Omakase Bar - Japanese Sushi & Ramen • 4.8 (820 reviews)",
            "Prime Burger Guild - Gourmet American Burgers • 4.7 (610 reviews)",
            "Spice Route Kitchen - North & South Indian • 4.8 (390 reviews)",
        ],
        "Menu": [
            "Truffle Prosciutto Pizza - $18.50 (Artisan Trattoria • 20 mins)",
            "Deluxe Sashimi Platter - $24.00 (Tokyo Omakase • 25 mins)",
            "Smoked Brioche Bacon Cheeseburger - $14.99 (Prime Burger • 15 mins)",
            "Royal Paneer Tikka Masala - $15.50 (Spice Route • 20 mins)",
            "Crispy Calamari & Herb Aioli - $11.00 (Artisan Trattoria • 10 mins)",
            "Belgian Dark Chocolate Lava Cake - $8.50 (Dessert • 12 mins)",
        ],
        "Orders": [
            "#FD-8410 Artisan Trattoria - Out for delivery (ETA 8 mins)",
            "#FD-8395 Tokyo Omakase - Preparing in kitchen",
            "#FD-8370 Prime Burger - Delivered",
        ],
    },
)

ECOMMERCE = DomainTemplate(
    key="ecommerce",
    label="E-Commerce Website",
    keywords=["e-commerce", "ecommerce", "shop", "store", "product", "catalog", "cart"],
    purpose_template="let customers browse products, manage a cart, and place orders",
    target_users=["Customers", "Store Administrators"],
    user_roles=["Customer", "Admin"],
    user_flow=["Customer browses products", "Customer adds products to cart", "Customer checks out", "Customer views order history", "Admin manages products"],
    features=["Product Catalog & Search", "Product Details", "Cart Management", "Checkout & Ordering", "Order History", "Admin Product Management"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Product", "fields": [("name", "string"), ("description", "text"), ("price", "float"), ("stock", "integer"), ("category", "string")]},
        {"name": "CartItem", "fields": [("user_id", "integer"), ("product_id", "integer"), ("quantity", "integer")], "relations": [("CartItem", "User"), ("CartItem", "Product")]},
        {"name": "Order", "fields": [("user_id", "integer"), ("status", "string"), ("total", "float"), ("created_at", "datetime")], "relations": [("Order", "User")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Featured products", "sections": ["hero", "cards"]},
        {"name": "Login", "purpose": "Authentication", "sections": ["form"]},
        {"name": "Products", "purpose": "Product catalog", "sections": ["list", "form"]},
        {"name": "Cart", "purpose": "Cart management", "sections": ["list"]},
        {"name": "Checkout", "purpose": "Place order", "sections": ["form", "detail"]},
        {"name": "Orders", "purpose": "Order history", "sections": ["list"]},
    ],
    sample_data={
        "Products": [
            "Sony WH-1000XM5 Wireless Headphones - $299.99 (Audio • ★★★★★ 4.9 • In Stock: 14)",
            "Apple Watch Series 9 GPS - $399.00 (Wearables • ★★★★★ 4.8 • In Stock: 22)",
            "Logitech MX Master 3S Mouse - $99.99 (Accessories • ★★★★★ 4.9 • In Stock: 35)",
            "Anker 737 140W Power Bank - $149.99 (Accessories • ★★★★★ 4.8 • In Stock: 40)",
            "Keychron Q1 Pro Mechanical Keyboard - $199.00 (Computing • ★★★★★ 4.9 • In Stock: 12)",
            "Dell UltraSharp 27 4K Monitor - $479.99 (Displays • ★★★★☆ 4.7 • In Stock: 8)",
        ],
        "Orders": [
            "#ORD-94821 - In Transit - $399.00 (1 item) • Alex Morgan (COD) • Free Shipping",
            "#ORD-92140 - Delivered - $249.98 (2 items) • Priya Sharma • Standard Delivery",
            "#ORD-89104 - Confirmed - $299.99 (1 item) • David Chen • Express Delivery",
            "#ORD-87612 - Processing - $579.98 (2 items) • Sarah Connor (COD) • Standard Delivery",
        ],
    },
)

EDUCATION = DomainTemplate(
    key="education",
    label="Learning Management System",
    keywords=["student", "school", "course", "learning", "education", "lms", "university", "college", "portal", "assignment", "grade"],
    purpose_template="let students enroll in courses, submit assignments, and track grades",
    target_users=["Students", "Teachers", "Administrators"],
    user_roles=["Student", "Teacher", "Admin"],
    user_flow=["Student registers and logs in", "Student browses and enrolls in courses", "Student submits assignments", "Teacher grades submissions", "Student views grades"],
    features=["Course Catalog & Enrollment", "Assignment Submission", "Grade Tracking", "Course Dashboard", "User Management"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Course", "fields": [("title", "string"), ("description", "text"), ("teacher_id", "integer")], "relations": [("Course", "User")]},
        {"name": "Enrollment", "fields": [("student_id", "integer"), ("course_id", "integer")], "relations": [("Enrollment", "User"), ("Enrollment", "Course")]},
        {"name": "Assignment", "fields": [("course_id", "integer"), ("title", "string"), ("due_date", "date")], "relations": [("Assignment", "Course")]},
        {"name": "Grade", "fields": [("assignment_id", "integer"), ("student_id", "integer"), ("score", "float")], "relations": [("Grade", "Assignment"), ("Grade", "User")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Overview and course highlights", "sections": ["hero", "stats", "cards"]},
        {"name": "Login", "purpose": "Authentication", "sections": ["form"]},
        {"name": "Courses", "purpose": "Course catalog and enrollment", "sections": ["list", "form"]},
        {"name": "My Courses", "purpose": "Enrolled courses", "sections": ["cards"]},
        {"name": "Assignments", "purpose": "Submit and view assignments", "sections": ["list", "form"]},
        {"name": "Grades", "purpose": "Track grades", "sections": ["list", "stats"]},
    ],
    sample_data={
        "Courses": ["Introduction to Python - Dr. Smith", "Data Structures - Prof. Lee", "Web Development - Ms. Clark"],
        "Assignments": ["Python Basics Exercise - due Oct 5", "Linked List Implementation - due Oct 8", "HTML Layout Task - due Oct 12"],
        "Grades": ["Python Basics: 92/100", "Data Structures: 85/100"],
    },
)

LIBRARY = DomainTemplate(
    key="library",
    label="Library Management System",
    keywords=["library", "book", "borrow", "catalog", "loan", "member", "librarian"],
    purpose_template="let members borrow books, librarians manage the catalog and loans, and admins manage users",
    target_users=["Members", "Librarians", "Administrators"],
    user_roles=["Member", "Librarian", "Admin"],
    user_flow=["Member registers and logs in", "Member searches the catalog and borrows a book", "Librarian manages catalog and loans", "Admin manages users", "Member views loan history"],
    features=["Catalog Search & Browsing", "Book Borrowing & Returns", "Loan Management", "Member Dashboard", "User Management (Admin)"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Book", "fields": [("title", "string"), ("author", "string"), ("isbn", "string"), ("copies", "integer"), ("status", "string")]},
        {"name": "Member", "fields": [("name", "string"), ("email", "string"), ("phone", "string")], "relations": [("Member", "User")]},
        {"name": "Loan", "fields": [("book_id", "integer"), ("member_id", "integer"), ("borrowed_on", "date"), ("due_on", "date"), ("status", "string")], "relations": [("Loan", "Book"), ("Loan", "Member")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Library overview and catalog highlights", "sections": ["hero", "stats", "cards"]},
        {"name": "Login", "purpose": "Authentication", "sections": ["form"]},
        {"name": "Catalog", "purpose": "Search and browse books", "sections": ["list", "form"]},
        {"name": "Borrow", "purpose": "Borrow a book", "sections": ["form", "list"]},
        {"name": "Loans", "purpose": "Manage loans and returns", "sections": ["list"]},
        {"name": "Dashboard", "purpose": "Member dashboard", "sections": ["stats", "list"]},
    ],
    sample_data={
        "Books": [
            "The Great Gatsby - F. Scott Fitzgerald • Classic Literature (Available)",
            "To Kill a Mockingbird - Harper Lee • Literature (Available)",
            "1984 - George Orwell • Dystopian Fiction (Borrowed)",
            "Clean Code - Robert C. Martin • Software Engineering (Available)",
            "Designing Data-Intensive Applications - Martin Kleppmann • Tech (Available)",
            "Thinking, Fast and Slow - Daniel Kahneman • Behavioral Science (Borrowed)",
        ],
        "Loans": [
            "#L-1082 - 1984 to Sarah Malik • Due Nov 10 (Active)",
            "#L-1075 - Thinking Fast & Slow to Ravi Kumar • Due Nov 05 (Active)",
            "#L-1051 - Clean Code to Ana Silva • Returned Oct 14 (Completed)",
        ],
        "Members": ["Sarah Malik (Card #M-401)", "Ravi Kumar (Card #M-382)", "Ana Silva (Card #M-219)", "John Doe (Card #M-105)"],
    },
)

GENERIC = DomainTemplate(
    key="generic",
    label="Custom Web Application",
    keywords=[],
    purpose_template="manage records and workflows for its users",
    target_users=["End Users", "Administrators"],
    user_roles=["User", "Admin"],
    user_flow=["User registers and logs in", "User creates and manages records", "User views record details", "Admin manages users"],
    features=["User Registration & Login", "Record Management (Create/List/Update/Delete)", "Dashboard", "Search & Filtering"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Record", "fields": [("user_id", "integer"), ("title", "string"), ("description", "text"), ("status", "string")], "relations": [("Record", "User")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Overview", "sections": ["hero", "stats", "cards"]},
        {"name": "Login", "purpose": "Authentication", "sections": ["form"]},
        {"name": "Records", "purpose": "Manage records", "sections": ["list", "form"]},
        {"name": "Dashboard", "purpose": "Summary dashboard", "sections": ["stats", "list"]},
    ],
    sample_data={"Records": ["First record - pending", "Second record - completed"]},
)

TASK = DomainTemplate(
    key="task",
    label="Task & Note Manager",
    keywords=["task", "todo", "to-do", "note", "notes", "checklist", "priority", "kanban"],
    purpose_template="manage personal and team tasks, organize notes with tags, and track progress",
    target_users=["Users", "Team Members", "Administrators"],
    user_roles=["User", "Admin"],
    user_flow=["User registers and logs in", "User creates and organizes tasks", "User writes and tags personal notes", "User tracks completion on the dashboard"],
    features=["User Registration & Login", "Task Management (Create/Edit/Delete)", "Personal Notes with Tags", "Progress Dashboard & Metrics", "Search & Filtering"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Task", "fields": [("user_id", "integer"), ("title", "string"), ("description", "text"), ("priority", "string"), ("due_date", "string"), ("status", "string")], "relations": [("Task", "User")]},
        {"name": "Note", "fields": [("user_id", "integer"), ("title", "string"), ("content", "text"), ("tags", "string")], "relations": [("Note", "User")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Overview of tasks and productivity features", "sections": ["hero", "stats", "cards"]},
        {"name": "Login", "purpose": "Authentication for returning users", "sections": ["form"]},
        {"name": "Tasks", "purpose": "Create, filter, and manage tasks", "sections": ["form", "list"]},
        {"name": "Notes", "purpose": "Create and browse personal notes with tags", "sections": ["form", "cards"]},
        {"name": "Dashboard", "purpose": "Task completion metrics and upcoming priorities", "sections": ["stats", "chart", "list"]},
    ],
    sample_data={
        "Tasks": [
            "Complete system architecture review - Completed",
            "Implement user authentication - Completed",
            "Design responsive dashboard - In Progress",
            "Prepare sprint release notes - Pending",
        ],
        "Notes": [
            "Q3 Project Roadmap #planning #strategy",
            "API Authentication Design & JWT tokens #backend #security",
            "UI Component Library styling guidelines #frontend #design",
        ],
    },
)

AI_ML = DomainTemplate(
    key="ai_ml",
    label="AI/ML Platform",
    keywords=["machine learning", "ml", "ai platform", "model training", "dataset", "neural network", "deep learning",
               "experiment tracking", "model versioning", "feature engineering", "mlops", "ai/ml", "artificial intelligence",
               "model deployment", "inference", "training pipeline", "data science", "jupyter", "pytorch", "tensorflow",
               "scikit", "mlflow", "kubeflow", "model registry", "hyperparameter", "accuracy", "loss", "epoch"],
    purpose_template="enable data scientists to manage datasets, train ML models, track experiments, version models, and monitor performance",
    target_users=["Data Scientists", "ML Engineers", "Research Scientists", "Platform Administrators"],
    user_roles=["Data Scientist", "ML Engineer", "Admin"],
    user_flow=[
        "Data scientist logs in and creates a new experiment",
        "Uploads or connects a dataset for training",
        "Configures model hyperparameters and launches a training run",
        "Monitors training metrics in real-time (loss, accuracy, epochs)",
        "Compares experiment results and selects the best model version",
        "Registers and deploys the model to production",
        "Monitors deployed model performance and drift",
    ],
    features=[
        "Dataset Management & Versioning",
        "Experiment Tracking & Comparison",
        "Model Training & Hyperparameter Tuning",
        "Model Versioning & Registry",
        "Real-time Training Metrics Dashboard",
        "Model Deployment & Serving",
        "Performance Monitoring & Drift Detection",
        "Team Collaboration & Role Management",
    ],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Dataset", "fields": [("user_id", "integer"), ("name", "string"), ("description", "text"), ("format", "string"), ("size_mb", "float"), ("status", "string"), ("version", "integer")], "relations": [("Dataset", "User")]},
        {"name": "Experiment", "fields": [("user_id", "integer"), ("name", "string"), ("description", "text"), ("algorithm", "string"), ("status", "string"), ("created_at", "datetime")], "relations": [("Experiment", "User")]},
        {"name": "TrainingRun", "fields": [("experiment_id", "integer"), ("dataset_id", "integer"), ("status", "string"), ("accuracy", "float"), ("loss", "float"), ("epochs", "integer"), ("started_at", "datetime"), ("finished_at", "datetime")], "relations": [("TrainingRun", "Experiment"), ("TrainingRun", "Dataset")]},
        {"name": "ModelVersion", "fields": [("experiment_id", "integer"), ("run_id", "integer"), ("version", "integer"), ("metrics", "text"), ("status", "string"), ("deployed", "boolean"), ("registered_at", "datetime")], "relations": [("ModelVersion", "Experiment"), ("ModelVersion", "TrainingRun")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Platform overview with live stats on models, experiments and datasets", "sections": ["hero", "stats", "cards"]},
        {"name": "Login", "purpose": "Authentication for data scientists and ML engineers", "sections": ["form"]},
        {"name": "Dashboard", "purpose": "Experiment dashboard — recent runs, accuracy trends, active jobs", "sections": ["stats", "chart", "list"]},
        {"name": "Datasets", "purpose": "Upload, version and manage training datasets", "sections": ["list", "form"]},
        {"name": "Experiments", "purpose": "Create experiments and compare training configurations", "sections": ["list", "form"]},
        {"name": "Training", "purpose": "Launch and monitor training runs with live metrics", "sections": ["form", "list"]},
        {"name": "Models", "purpose": "Browse, register and deploy versioned model artifacts", "sections": ["cards", "list"]},
    ],
    sample_data={
        "Experiments": [
            "ResNet-50 Image Classifier — Accuracy 94.2% (Completed)",
            "BERT Sentiment Analysis — F1 0.91 (Completed)",
            "LightGBM Churn Predictor — AUC 0.87 (In Progress)",
            "GPT-2 Fine-tune — Loss 1.23 (Queued)",
        ],
        "Datasets": [
            "ImageNet Subset v3 — 50K samples (Ready)",
            "Customer Reviews NLP — 120K rows (Ready)",
            "Churn Dataset Q3 — 85K rows (Processing)",
        ],
        "Models": [
            "ResNet-50 v2 — Prod (Deployed)",
            "BERT Sentiment v1 — Staged",
            "LightGBM Churn v3 — Registered",
        ],
    },
)

CRM = DomainTemplate(
    key="crm",
    label="CRM & Sales Platform",
    keywords=["crm", "customer relationship", "sales", "lead", "pipeline", "deal", "contact", "prospect", "account management", "sales rep", "salesforce"],
    purpose_template="help sales teams manage leads, track deals through a pipeline, and nurture customer relationships",
    target_users=["Sales Representatives", "Sales Managers", "Account Executives"],
    user_roles=["Sales Rep", "Manager", "Admin"],
    user_flow=["Sales rep logs in and reviews the pipeline", "Creates a new lead or contact", "Advances a deal through pipeline stages", "Logs a call or meeting activity", "Manager reviews team performance dashboard"],
    features=["Lead & Contact Management", "Deal Pipeline & Stages", "Activity Logging (calls, emails, meetings)", "Sales Dashboard & Reports", "Team Performance Analytics"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Contact", "fields": [("name", "string"), ("email", "string"), ("phone", "string"), ("company", "string"), ("status", "string")], "relations": []},
        {"name": "Deal", "fields": [("contact_id", "integer"), ("owner_id", "integer"), ("title", "string"), ("value", "float"), ("stage", "string"), ("close_date", "date")], "relations": [("Deal", "Contact"), ("Deal", "User")]},
        {"name": "Activity", "fields": [("deal_id", "integer"), ("user_id", "integer"), ("type", "string"), ("notes", "text"), ("logged_at", "datetime")], "relations": [("Activity", "Deal"), ("Activity", "User")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "CRM overview with pipeline stats and recent activity", "sections": ["hero", "stats", "cards"]},
        {"name": "Login", "purpose": "Authentication", "sections": ["form"]},
        {"name": "Dashboard", "purpose": "Sales pipeline overview and team metrics", "sections": ["stats", "chart", "list"]},
        {"name": "Contacts", "purpose": "Browse and manage contacts and leads", "sections": ["list", "form"]},
        {"name": "Deals", "purpose": "Manage deals through pipeline stages", "sections": ["list", "form"]},
        {"name": "Activities", "purpose": "Log and review calls, emails, and meetings", "sections": ["form", "list"]},
    ],
    sample_data={
        "Contacts": ["Priya Sharma — Acme Corp (Lead)", "James Lee — TechCorp (Customer)", "Sara Chen — GlobalSales (Prospect)"],
        "Deals": ["Enterprise Upgrade — $45K — Proposal", "New Logo — $12K — Qualification", "Renewal — $8K — Closed Won"],
        "Activities": ["Call with Priya — Follow-up sent", "Demo scheduled with James Lee", "Email to Sara Chen — Intro deck"],
    },
)

HR = DomainTemplate(
    key="hr",
    label="HR & Recruitment Platform",
    keywords=["hr", "human resources", "recruitment", "employee", "candidate", "hiring", "onboarding", "payroll", "leave", "attendance", "job posting", "applicant"],
    purpose_template="streamline hiring, employee management, leave tracking and performance reviews for HR teams",
    target_users=["HR Managers", "Employees", "Recruiters", "Administrators"],
    user_roles=["HR Manager", "Employee", "Recruiter", "Admin"],
    user_flow=["HR posts a job opening", "Candidates apply and HR reviews applications", "Recruiter schedules interviews and evaluates candidates", "HR onboards hired employee", "Employee manages leaves and views payslips"],
    features=["Job Posting & Applications", "Candidate Tracking & Interview Scheduling", "Employee Directory & Profiles", "Leave Management & Approvals", "Performance Reviews", "Payroll & Payslips"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Employee", "fields": [("user_id", "integer"), ("name", "string"), ("department", "string"), ("position", "string"), ("start_date", "date"), ("status", "string")], "relations": [("Employee", "User")]},
        {"name": "JobPosting", "fields": [("title", "string"), ("department", "string"), ("description", "text"), ("status", "string"), ("posted_at", "datetime")], "relations": []},
        {"name": "Application", "fields": [("job_id", "integer"), ("candidate_name", "string"), ("email", "string"), ("status", "string"), ("applied_at", "datetime")], "relations": [("Application", "JobPosting")]},
        {"name": "LeaveRequest", "fields": [("employee_id", "integer"), ("leave_type", "string"), ("start_date", "date"), ("end_date", "date"), ("status", "string")], "relations": [("LeaveRequest", "Employee")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "HR platform overview with headcount, open roles and leave stats", "sections": ["hero", "stats", "cards"]},
        {"name": "Login", "purpose": "Authentication", "sections": ["form"]},
        {"name": "Dashboard", "purpose": "HR metrics: headcount, pipeline, leaves pending", "sections": ["stats", "chart", "list"]},
        {"name": "Employees", "purpose": "Browse and manage employee directory", "sections": ["list", "cards"]},
        {"name": "Jobs", "purpose": "Post jobs and track applicant pipeline", "sections": ["list", "form"]},
        {"name": "Leave", "purpose": "Request and approve leave", "sections": ["form", "list"]},
    ],
    sample_data={
        "Employees": ["Alice Johnson — Engineering (Active)", "Bob Smith — Marketing (Active)", "Carol White — HR (Active)"],
        "Jobs": ["Senior Backend Engineer — 12 applicants (Open)", "UX Designer — 8 applicants (Open)", "Marketing Analyst — 3 applicants (Closed)"],
        "Leave": ["Alice Johnson — Annual Leave 5 days (Approved)", "Bob Smith — Sick Leave 2 days (Pending)"],
    },
)

FINANCE = DomainTemplate(
    key="finance",
    label="Finance & Accounting Platform",
    keywords=["finance", "accounting", "invoice", "expense", "budget", "transaction", "payment", "payroll", "ledger", "tax", "financial report", "cash flow"],
    purpose_template="track income, expenses, invoices, and generate financial reports for businesses",
    target_users=["Accountants", "Business Owners", "Finance Managers", "Employees"],
    user_roles=["Accountant", "Manager", "Employee"],
    user_flow=["Accountant logs in and reviews the dashboard", "Creates or reviews invoices", "Records an expense with a category", "Approves or rejects payment requests", "Generates a monthly financial report"],
    features=["Invoice Management", "Expense Tracking & Categorization", "Budget Planning", "Financial Reports & Charts", "Payment Requests & Approvals", "Dashboard & Cash Flow"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Invoice", "fields": [("user_id", "integer"), ("client_name", "string"), ("amount", "float"), ("status", "string"), ("due_date", "date"), ("created_at", "datetime")], "relations": [("Invoice", "User")]},
        {"name": "Expense", "fields": [("user_id", "integer"), ("category", "string"), ("amount", "float"), ("description", "text"), ("date", "date"), ("status", "string")], "relations": [("Expense", "User")]},
        {"name": "Budget", "fields": [("category", "string"), ("allocated", "float"), ("spent", "float"), ("period", "string")], "relations": []},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Finance platform overview with revenue, expense and profit stats", "sections": ["hero", "stats", "cards"]},
        {"name": "Login", "purpose": "Authentication", "sections": ["form"]},
        {"name": "Dashboard", "purpose": "Financial dashboard — revenue vs expense, cash flow chart", "sections": ["stats", "chart", "list"]},
        {"name": "Invoices", "purpose": "Create and manage client invoices", "sections": ["list", "form"]},
        {"name": "Expenses", "purpose": "Record and categorize business expenses", "sections": ["form", "list"]},
        {"name": "Budget", "purpose": "Set and monitor departmental budgets", "sections": ["list", "chart"]},
    ],
    sample_data={
        "Invoices": ["INV-2024-001 Acme Corp — $4,500 (Paid)", "INV-2024-002 TechCorp — $12,000 (Pending)", "INV-2024-003 GlobalSales — $3,200 (Overdue)"],
        "Expenses": ["Office Supplies — $320 (Approved)", "Cloud Hosting — $850 (Approved)", "Team Lunch — $240 (Pending)"],
        "Budget": ["Engineering — $50K allocated / $38K spent", "Marketing — $20K allocated / $18K spent"],
    },
)

COMPUTER_VISION = DomainTemplate(
    key="computer_vision",
    label="Computer Vision & Object Detection Studio",
    keywords=["computer vision", "vision", "yolo", "opencv", "object detection", "bounding box", "camera", "image segmentation", "defect detection"],
    purpose_template="provide real-time video analytics, automated defect inspection, and deep learning computer vision inference",
    target_users=["ML Engineers", "Quality Inspectors", "Robotics Developers", "System Operators"],
    user_roles=["Vision Engineer", "Quality Inspector", "Administrator"],
    user_flow=["Operator streams image or video feed", "YOLOv8 deep learning pipeline detects objects", "Operator adjusts confidence thresholds", "System flags anomalies and logs detection telemetry", "Generates inspection reports"],
    features=["Live Detection Canvas", "Bounding Box Visualizer", "Confidence Filtering", "Inspection Telemetry", "Dataset & Label Studio", "Edge Device Streaming"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Dataset", "fields": [("name", "string"), ("image_count", "integer"), ("format", "string"), ("created_at", "datetime")], "relations": []},
        {"name": "DetectionRun", "fields": [("dataset_id", "integer"), ("model_name", "string"), ("confidence_threshold", "float"), ("latency_ms", "float"), ("status", "string")], "relations": [("DetectionRun", "Dataset")]},
        {"name": "DetectedObject", "fields": [("detection_run_id", "integer"), ("class_label", "string"), ("confidence", "float"), ("bbox", "string")], "relations": [("DetectedObject", "DetectionRun")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Overview of active vision pipelines, cameras, and model telemetry", "sections": ["hero", "stats", "cards"]},
        {"name": "Vision Studio", "purpose": "Interactive object detection canvas with dynamic confidence threshold filtering", "sections": ["computer_vision"]},
        {"name": "Datasets", "purpose": "Manage training and validation imagery sets", "sections": ["list", "form"]},
        {"name": "Detections Log", "purpose": "Historical inference telemetry and audit records", "sections": ["list"]},
    ],
    sample_data={
        "Datasets": ["COCO-2017 Inspection Subset — 14,000 images", "Factory Defect High-Res — 4,200 images (Augmented)", "Traffic Flow 4K Cam — 8,900 frames"],
        "Detections": ["#DET-901 Defect Detected (96.2% conf) — BBox [150, 80, 320, 200]", "#DET-899 Surface Scratch (84.5% conf) — BBox [550, 140, 280, 180]", "#DET-892 Normal Component (94.1% conf) — BBox [750, 60, 180, 100]"],
        "Cameras": ["Line-A High-Speed Optical (60 FPS • 1080p)", "Line-B Thermal Scanner (30 FPS • 720p)"],
    },
)

GENAI_RAG = DomainTemplate(
    key="genai_rag",
    label="Generative AI & Semantic Retrieval Studio",
    keywords=["generative ai", "llm", "rag", "retrieval", "vector", "embedding", "chatbot", "langchain", "llamaindex", "prompt", "chat interface", "knowledge base"],
    purpose_template="deliver contextual AI chat, semantic document retrieval, and prompt engineering with strict hallucination guardrails",
    target_users=["Knowledge Workers", "Researchers", "Support Specialists", "Developers"],
    user_roles=["Knowledge Engineer", "User", "Administrator"],
    user_flow=["User uploads enterprise documents", "System chunks and indexes embeddings into vector store", "User enters prompt in chat interface", "Engine performs hybrid semantic retrieval", "LLM synthesizes response with inline citations"],
    features=["Contextual RAG Chat", "Prompt Parameter Tuner", "Vector Knowledge Manager", "Semantic Citation Inspector", "Token Usage Telemetry", "Audit & Compliance Logging"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Document", "fields": [("title", "string"), ("file_type", "string"), ("chunk_count", "integer"), ("indexed_at", "datetime")], "relations": []},
        {"name": "ChatSession", "fields": [("user_id", "integer"), ("title", "string"), ("model", "string"), ("temperature", "float")], "relations": [("ChatSession", "User")]},
        {"name": "Message", "fields": [("session_id", "integer"), ("role", "string"), ("content", "text"), ("tokens", "integer"), ("latency_ms", "float")], "relations": [("Message", "ChatSession")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Generative AI knowledge hub overview and usage telemetry", "sections": ["hero", "stats", "cards"]},
        {"name": "RAG Studio", "purpose": "Interactive prompt tuning, semantic retrieval inspector, and live AI conversation", "sections": ["genai_rag"]},
        {"name": "Knowledge Base", "purpose": "Document index and vector chunk manager", "sections": ["list", "form"]},
        {"name": "Audit Logs", "purpose": "Token usage, latency, and compliance audit trail", "sections": ["list"]},
    ],
    sample_data={
        "Documents": ["Enterprise Architecture Guide v2.4 (142 pages • Indexed)", "Corporate Security & Compliance Policy (88 pages • Indexed)", "Product API Reference Manual (210 pages • Indexed)"],
        "Logs": ["Query #892: 'What is our encryption standard?' (Tokens: 48 • Cosine: 0.942)", "Query #891: 'How are backups scheduled?' (Tokens: 36 • Cosine: 0.918)"],
    },
)

AUTOMATION = DomainTemplate(
    key="automation",
    label="Intelligent Automation & Workflow Engine",
    keywords=["automation", "workflow", "rpa", "pipeline", "dag", "orchestration", "cron", "playwright", "task runner", "job queue"],
    purpose_template="automate complex multi-step workflows, ETL data pipelines, and robotic process tasks with real-time DAG execution",
    target_users=["Automation Engineers", "DevOps Specialists", "Operations Teams", "Business Analysts"],
    user_roles=["Automation Architect", "Operator", "Auditor"],
    user_flow=["Architect configures trigger and DAG nodes", "Event or schedule activates pipeline", "Nodes execute in topological order", "System captures step telemetry and logs", "Dispatches alerts or persistent results"],
    features=["Visual DAG Workflow Studio", "Step-by-Step Execution Simulator", "Trigger Configuration", "Execution Audit Logs", "Failure Auto-Retry", "Webhook Integration"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Workflow", "fields": [("name", "string"), ("trigger_type", "string"), ("cron_schedule", "string"), ("status", "string")], "relations": []},
        {"name": "ExecutionRun", "fields": [("workflow_id", "integer"), ("status", "string"), ("duration_ms", "float"), ("started_at", "datetime")], "relations": [("ExecutionRun", "Workflow")]},
        {"name": "TaskLog", "fields": [("execution_id", "integer"), ("node_name", "string"), ("log_level", "string"), ("message", "text")], "relations": [("TaskLog", "ExecutionRun")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "Automation orchestrator overview, active schedules, and success rates", "sections": ["hero", "stats", "cards"]},
        {"name": "DAG Studio", "purpose": "Visual workflow builder and real-time execution engine", "sections": ["automation_dag"]},
        {"name": "Workflows", "purpose": "Configured scheduled and event-driven pipelines", "sections": ["list", "form"]},
        {"name": "Execution Logs", "purpose": "Audit trail of pipeline runs and status", "sections": ["list"]},
    ],
    sample_data={
        "Workflows": ["Nightly Financial Ingest & Reconciliation (Daily @ 02:00 UTC • Active)", "Lead Enrichment & CRM Synchronization (Event-Driven • Active)", "Server Health & Anomaly Triage (Every 5 mins • Active)"],
        "Logs": ["Run #4012 (Nightly Ingest) — 1,240 records processed (SUCCESS • 1.4s)", "Run #4011 (Lead Sync) — 85 contacts synced (SUCCESS • 0.8s)"],
    },
)

API_BACKEND = DomainTemplate(
    key="api_backend",
    label="REST API & Microservice Studio",
    keywords=["rest api", "backend service", "microservice", "api gateway", "endpoints", "swagger", "graphql", "crud api"],
    purpose_template="provide secure, high-throughput RESTful API endpoints, token authentication, and live interactive request testing",
    target_users=["Backend Engineers", "API Consumers", "DevOps Engineers", "Technical Architects"],
    user_roles=["API Developer", "Client Consumer", "Administrator"],
    user_flow=["Developer reviews API contract", "Selects endpoint in interactive console", "Submits test payload", "Inspects status code, latency and response headers", "Exports OpenAPI specification"],
    features=["Interactive API Test Console", "Route Inventory & Contracts", "API Key Management", "Rate Limiting & Telemetry", "OpenAPI Specification Export", "JWT Authentication"],
    entities=[
        {"name": "User", "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]},
        {"name": "Endpoint", "fields": [("method", "string"), ("path", "string"), ("description", "string"), ("auth_required", "boolean")], "relations": []},
        {"name": "ApiKey", "fields": [("user_id", "integer"), ("key_prefix", "string"), ("rate_limit_per_min", "integer"), ("expires_at", "datetime")], "relations": [("ApiKey", "User")]},
        {"name": "ApiRequestLog", "fields": [("endpoint_id", "integer"), ("status_code", "integer"), ("latency_ms", "float"), ("timestamp", "datetime")], "relations": [("ApiRequestLog", "Endpoint")]},
    ],
    prototype_screens=[
        {"name": "Home", "purpose": "API Gateway overview, traffic telemetry, and endpoint inventory", "sections": ["hero", "stats", "cards"]},
        {"name": "API Console", "purpose": "Interactive endpoint request runner with JSON response viewer", "sections": ["api_console"]},
        {"name": "Endpoints", "purpose": "Registered route inventory and schema contracts", "sections": ["list"]},
        {"name": "Access Keys", "purpose": "Manage API tokens and rate limits", "sections": ["form", "list"]},
    ],
    sample_data={
        "Endpoints": ["POST /api/v1/predict (ML Inference • 1.4ms latency)", "GET /api/v1/records (Entity Query • 0.8ms latency)", "POST /api/v1/pipeline/run (Async Job • 12ms latency)"],
        "Keys": ["Production-Server-Key (Rate: 10,000 req/min • Active)", "Staging-Integration-Token (Rate: 1,000 req/min • Active)"],
    },
)

DOMAINS = [
    HOSPITAL,
    FOOD,
    ECOMMERCE,
    EDUCATION,
    LIBRARY,
    TASK,
    AI_ML,
    CRM,
    HR,
    FINANCE,
    COMPUTER_VISION,
    GENAI_RAG,
    AUTOMATION,
    API_BACKEND,
    GENERIC,
]


def detect_domain(requirement: str) -> DomainTemplate:
    text = (requirement or "").lower()
    best, best_score = GENERIC, 0
    for domain in DOMAINS:
        if domain.key == "generic":
            continue
        score = sum(1 for kw in domain.keywords if kw in text)
        if score > best_score:
            best, best_score = domain, score
    return best


def extract_app_name(requirement: str, domain: DomainTemplate) -> str:
    text = (requirement or "").strip()
    m = re.search(
        r"(?:build|create|develop|make)\s+(?:me\s+)?(?:a|an|the)?\s*([A-Za-z0-9 \-&]+?(?:System|Application|Platform|Portal|Website|App|Marketplace|Store))",
        text,
        re.IGNORECASE,
    )
    if m:
        name = m.group(1).strip()
        return name[0].upper() + name[1:]
    return domain.label


def extract_extra_features(requirement: str, known_features: list[str]) -> list[str]:
    """Detect additional features explicitly mentioned in the requirement text."""
    text = (requirement or "").lower()
    extras: list[str] = []
    extra_keywords = [
        ("cancel appointment", "Appointment Cancellation"),
        ("reschedule", "Appointment Rescheduling"),
        ("payment", "Payment Processing"),
        ("notification", "Notifications"),
        ("report", "Reports & Analytics"),
        ("chat", "In-App Chat"),
        ("review", "Ratings & Reviews"),
        ("inventory", "Inventory Management"),
        ("feedback", "Feedback Management"),
        ("track", "Order/Status Tracking"),
        # AI/ML platform extras
        ("experiment tracking", "Experiment Tracking"),
        ("model versioning", "Model Versioning & Registry"),
        ("hyperparameter", "Hyperparameter Tuning"),
        ("model deployment", "Model Deployment & Serving"),
        ("drift", "Model Drift Detection"),
        ("pipeline", "Training Pipeline Automation"),
        ("collaboration", "Team Collaboration"),
        # CRM extras
        ("lead scoring", "Lead Scoring & Prioritization"),
        ("email campaign", "Email Campaigns"),
        ("sales forecast", "Sales Forecasting"),
        # HR extras
        ("performance review", "Performance Reviews"),
        ("onboarding", "Employee Onboarding"),
        ("payroll", "Payroll Management"),
        # Finance extras
        ("tax", "Tax Management"),
        ("cash flow", "Cash Flow Analysis"),
        ("budget", "Budget Management"),
    ]
    for kw, feature in extra_keywords:
        if kw in text and feature not in known_features and feature not in extras:
            extras.append(feature)
    return extras


def normalize_entities(entities: list[dict]) -> list[dict]:
    """Normalize entity dicts to the codegen-internal format.

    Accepts DatabaseSchemaResult-style dicts (fields/relations as dicts) as well as
    domain-template style (fields/relations as tuples) and returns a uniform shape:
    {"name", "table", "fields": [(name, type)], "relations": [(from, to)], "description"}.
    Ensures PascalCase singular entity names, valid plural table names, and a consistent User entity.
    """
    from app.services.codegen.database_sql import _table_name

    def _normalize_name(raw: str) -> tuple[str, str]:
        s = raw.strip()
        parts = re.split(r'[_ \-]+', s)
        # Preserve internal capitals across repeated normalization of model names.
        pascal = "".join(p.capitalize() if p.isupper() else p[0].upper() + p[1:] for p in parts if p)
        if pascal.lower() in ("user", "users"):
            return "User", "users"
        if pascal.endswith("ies") and len(pascal) > 4:
            singular = pascal[:-3] + "y"
        elif pascal.endswith("s") and not pascal.endswith("ss") and len(pascal) > 3:
            singular = pascal[:-1]
        else:
            singular = pascal
        table = s.lower()
        if not table.endswith("s"):
            table += "s"
        return singular, table

    normalized = []
    for e in entities or []:
        raw_name = e.get("name", "Record")
        class_name, table_name = _normalize_name(raw_name)
        if e.get("table"):
            table_name = e.get("table").lower()
        fields: list[tuple] = []
        for f in e.get("fields", []):
            if isinstance(f, dict):
                fname = f.get("name", "field")
                if fname.lower() == "id":
                    continue
                fields.append((fname, f.get("type", "string")))
            else:
                fname = f[0]
                if fname.lower() == "id":
                    continue
                fields.append((fname, f[1] if len(f) > 1 else "string"))
        relations: list[tuple] = []
        for r in e.get("relations", []):
            if isinstance(r, dict):
                relations.append((r.get("from_entity", ""), r.get("to_entity", "")))
            else:
                relations.append((r[0], r[1] if len(r) > 1 else ""))
        keys = {field["name"] for field in e.get("fields", [])
                if isinstance(field, dict) and field.get("unique_key")}
        keys.update(e.get("unique_keys", []))
        unique_keys = [name for name, typ in fields if name in keys and typ in ("string", "text")
                       and name not in {"owner_id", "password", "password_hash", "role"} and class_name != "User"]
        normalized.append(
            {
                **({"unique_keys": unique_keys} if unique_keys else {}),
                "name": class_name,
                "table": table_name,
                "fields": fields,
                "relations": relations,
                "description": e.get("description", ""),
            }
        )

    has_user = False
    for e in normalized:
        if e["name"] == "User":
            has_user = True
            existing_fnames = {f[0].lower() for f in e["fields"]}
            for req_name, req_type in [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")]:
                if req_name not in existing_fnames:
                    e["fields"].append((req_name, req_type))

    if not has_user:
        normalized.insert(0, {
            "name": "User",
            "table": "users",
            "fields": [("name", "string"), ("email", "string"), ("password_hash", "string"), ("role", "string")],
            "relations": [],
            "description": "System user account",
        })

    import keyword
    names = set()
    tables = set()
    for entity in normalized:
        identifiers = [entity["name"], entity["table"]] + [name for name, _ in entity["fields"]]
        if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name) or keyword.iskeyword(name) for name in identifiers):
            raise ValueError("Schema contains an invalid code identifier")
        if entity["name"].lower() in names or entity["table"] in tables:
            raise ValueError("Entity and table names must be unique")
        names.add(entity["name"].lower())
        tables.add(entity["table"])
        entity["fields"] = [(field, typ) for field, typ in entity["fields"] if field != "owner_id"]
    return normalized
