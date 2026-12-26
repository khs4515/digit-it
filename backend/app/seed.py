"""Rich, realistic fictional demonstration data for immediate evaluation.

Creates:
- 1 Admin, 3 Instructors, 6 Students (with easy documented test credentials)
- 7 department-specific Courses with realistic enrollments
- 11 Learning Materials with real searchable text content for AI generation
- 7 Assessments (published+released, published+hidden, draft with pending AI questions!)
- Real graded attempts across multiple topics so dashboards, charts, and <50%
  personalized recommendations populate immediately from actual DB records.
"""
from datetime import timedelta
from sqlalchemy.orm import Session
from app.auth import hash_password
from app.time_utils import utcnow
from app.analytics_service import sync_student_recommendations
from app.models import (
    Assessment,
    AssessmentAttempt,
    AttemptAnswer,
    Course,
    Enrollment,
    LearningMaterial,
    Question,
    User,
)


def _ago(days: int = 0, hours: int = 0):
    return utcnow() - timedelta(days=days, hours=hours)


def _ahead(days: int = 7):
    return utcnow() + timedelta(days=days)


def seed_database(db: Session) -> bool:
    """Seed fictional demo data only if the database has no users yet."""
    if db.query(User).count() > 0:
        return False

    # 1. Users
    admin = User(
        full_name="Ananya Deshmukh",
        email="admin@scholarpulse.edu",
        password_hash=hash_password("Admin@123"),
        role="admin",
        department="Admin",
    )
    inst1 = User(
        full_name="Rajesh Kulkarni",
        email="rajesh.kulkarni@scholarpulse.edu",
        password_hash=hash_password("Instructor@123"),
        role="instructor",
        department="Computer Science",
    )
    inst2 = User(
        full_name="Meera Nair",
        email="meera.nair@scholarpulse.edu",
        password_hash=hash_password("Instructor@123"),
        role="instructor",
        department="Data Science",
    )
    inst3 = User(
        full_name="Anirudh",
        email="anirudh@scholarpulse.edu",
        password_hash=hash_password("Instructor@123"),
        role="instructor",
        department="Information Technology",
    )
    # Staff emails use the @scholarpulse.edu domain. Students use normal
    # personal email addresses, like any other public application.
    students_data = [
        ("Aarav Sharma", "aarav.sharma@gmail.com", "cs01", "Computer Science"),
        ("Priya Patel", "priya.patel@gmail.com", "cs02", "Computer Science"),
        ("Rohan Verma", "rohan.verma@gmail.com", "it01", "Information Technology"),
        ("Sneha Reddy", "sneha.reddy@gmail.com", "ds01", "Data Science"),
        ("Karthik Iyer", "karthik.iyer@gmail.com", "cs03", "Computer Science"),
        ("Nisha Kapoor", "nisha.kapoor@gmail.com", "ds02", "Data Science"),
    ]
    students = [
        User(
            full_name=name,
            email=email,
            password_hash=hash_password("Student@123"),
            role="student",
            roll_number=roll,
            department=dept,
        )
        for name, email, roll, dept in students_data
    ]

    db.add_all([admin, inst1, inst2, inst3, *students])
    db.flush()

    # 2. Courses
    c_dbms = Course(
        code="CS301",
        title="Database Management Systems",
        description="Relational modeling, SQL query optimization, normalization, indexing, and ACID transactions using MySQL.",
        category="Core CS",
        semester="Fall 2026",
        instructor_id=inst1.id,
    )
    c_web = Course(
        code="CS304",
        title="Full-Stack Web Engineering",
        description="Modern REST APIs with Python FastAPI, responsive React architecture, authentication, and deployment.",
        category="Software Engineering",
        semester="Fall 2026",
        instructor_id=inst1.id,
    )
    c_dsa = Course(
        code="CS205",
        title="Data Structures & Algorithms",
        description="Problem-solving foundations covering trees, graphs, hashing, heaps, and complexity analysis.",
        category="Core CS",
        semester="Fall 2026",
        instructor_id=inst1.id,
    )
    c_ml = Course(
        code="DS402",
        title="Applied Machine Learning",
        description="Supervised learning, evaluation metrics, regularization, and feature engineering for real datasets.",
        category="Data Science",
        semester="Fall 2026",
        instructor_id=inst2.id,
    )
    c_ds_viz = Course(
        code="DS401",
        title="Data Visualization & Dashboards",
        description="Chart selection, visual encoding, dashboard design, and telling clear stories with data.",
        category="Data Science",
        semester="Fall 2026",
        instructor_id=inst2.id,
    )
    c_net = Course(
        code="IT301",
        title="Computer Networks",
        description="OSI and TCP/IP layers, transport protocols, DNS, IPv4 addressing, and subnetting.",
        category="Core IT",
        semester="Fall 2026",
        instructor_id=inst3.id,
    )
    c_cyber = Course(
        code="IT302",
        title="Cyber Security Fundamentals",
        description="CIA triad, secure web application controls, common attacks, and defensive practices.",
        category="IT Security",
        semester="Fall 2026",
        instructor_id=inst3.id,
    )
    db.add_all([c_dbms, c_web, c_dsa, c_ml, c_ds_viz, c_net, c_cyber])
    db.flush()

    # 3. Enrollments: each student takes only the subjects of their own department.
    # CS: Aarav, Priya, Karthik | IT: Rohan | DS: Sneha, Nisha
    cs_students = [students[0], students[1], students[4]]
    ds_students = [students[3], students[5]]
    it_students = [students[2]]
    enroll_pairs = [
        *[(course.id, s.id) for course in (c_dbms, c_web, c_dsa) for s in cs_students],
        *[(course.id, s.id) for course in (c_ml, c_ds_viz) for s in ds_students],
        *[(course.id, s.id) for course in (c_net, c_cyber) for s in it_students],
    ]
    for cid, sid in enroll_pairs:
        db.add(Enrollment(course_id=cid, student_id=sid))
    db.flush()

    # 4. Learning Materials (rich text so AI material-grounded generator works immediately!)
    materials = [
        LearningMaterial(
            course_id=c_dbms.id,
            title="SQL Joins, Grouping & Indexing Guide",
            topic="SQL",
            material_type="note",
            description="Practical reference for joins, HAVING vs WHERE, composite B-Tree indexes, and query plans.",
            content_text=(
                "SQL uses relational set operations to query structured tables efficiently. "
                "INNER JOIN returns only rows with matching keys in both tables. "
                "LEFT JOIN preserves every row from the left table and fills unmatched right columns with NULL. "
                "HAVING filters aggregated groups after GROUP BY, whereas WHERE filters individual rows before grouping. "
                "A composite index follows the leftmost prefix rule in MySQL InnoDB B-Trees. "
                "Wrapping indexed columns inside functions makes predicates non-SARGable and disables index range scans. "
                "EXPLAIN ANALYZE reveals actual row estimates and execution timing for slow SQL queries."
            ),
            uploaded_by=inst1.id,
            created_at=_ago(18),
        ),
        LearningMaterial(
            course_id=c_dbms.id,
            title="Normalization Cheat Sheet (1NF to BCNF)",
            topic="Normalization",
            material_type="note",
            description="Step-by-step decomposition rules eliminating update, insert, and delete anomalies.",
            content_text=(
                "Database normalization reduces redundancy and prevents modification anomalies. "
                "First Normal Form requires every attribute to hold atomic, indivisible values without repeating groups. "
                "Second Normal Form removes partial dependencies where non-key attributes depend on only part of a composite primary key. "
                "Third Normal Form eliminates transitive dependencies between non-key attributes. "
                "Boyce-Codd Normal Form guarantees that for every non-trivial functional dependency X determines Y, X is a superkey."
            ),
            uploaded_by=inst1.id,
            created_at=_ago(16),
        ),
        LearningMaterial(
            course_id=c_dbms.id,
            title="Transactions, ACID & MVCC Isolation",
            topic="Transactions",
            material_type="note",
            description="Understanding InnoDB locking, isolation levels, and consistent snapshot reads.",
            content_text=(
                "ACID stands for Atomicity, Consistency, Isolation, and Durability. "
                "Atomicity ensures a transaction either commits completely or rolls back entirely. "
                "REPEATABLE READ is the default isolation level in MySQL InnoDB and prevents dirty reads and non-repeatable reads. "
                "MVCC provides non-blocking consistent reads using row version snapshots and undo logs."
            ),
            uploaded_by=inst1.id,
            created_at=_ago(12),
        ),
        LearningMaterial(
            course_id=c_web.id,
            title="React Hooks & State Reconciliation",
            topic="React",
            material_type="note",
            description="Best practices for useState, useEffect cleanup, stable keys, and memoization.",
            content_text=(
                "React manages UI declaratively by reconciling virtual DOM trees on state updates. "
                "useState stores local component state across renders and triggers re-renders on updates. "
                "useEffect cleanup functions prevent duplicate timers, stale subscriptions, and memory leaks. "
                "Stable unique key props allow React to accurately track list additions, removals, and reordering. "
                "React.memo prevents unnecessary child re-renders when props remain shallowly equal."
            ),
            uploaded_by=inst1.id,
            created_at=_ago(14),
        ),
        LearningMaterial(
            course_id=c_web.id,
            title="REST API Security & JWT Authentication",
            topic="Authentication",
            material_type="note",
            description="Password hashing with bcrypt, bearer JWTs, and server-side RBAC enforcement.",
            content_text=(
                "Role-based access control enforces authorization strictly on the server for every API route. "
                "Passwords must always be stored as salted bcrypt hashes rather than plaintext or reversible encryption. "
                "JWT bearer tokens carry signed claims such as subject user ID, role, and expiration timestamp."
            ),
            uploaded_by=inst1.id,
            created_at=_ago(10),
        ),
        LearningMaterial(
            course_id=c_dsa.id,
            title="Graph Traversals: BFS, DFS & Shortest Paths",
            topic="Algorithms",
            material_type="note",
            description="Complexity analysis and shortest path strategies on weighted and unweighted graphs.",
            content_text=(
                "Binary search achieves logarithmic O(log n) worst-case time complexity on sorted arrays. "
                "Breadth-First Search explores vertices level by level and guarantees shortest paths in unweighted graphs. "
                "Dijkstra algorithm uses a min-heap priority queue to compute shortest paths when all edge weights are non-negative. "
                "Negative edge weights break Dijkstra greedy assumptions and require Bellman-Ford instead."
            ),
            uploaded_by=inst1.id,
            created_at=_ago(15),
        ),
        LearningMaterial(
            course_id=c_dsa.id,
            title="Stacks, Queues, Trees & Hash Tables",
            topic="Data Structures",
            material_type="note",
            description="Core abstract data types, BST traversals, and hash collision tradeoffs.",
            content_text=(
                "A Stack enforces Last-In First-Out access order while a Queue enforces First-In First-Out order. "
                "Hash Tables provide O(1) expected lookup time with a well-distributed hash function. "
                "In-order traversal of a Binary Search Tree always visits keys in sorted non-decreasing order."
            ),
            uploaded_by=inst1.id,
            created_at=_ago(11),
        ),
        LearningMaterial(
            course_id=c_ml.id,
            title="Evaluation Metrics & Regularization",
            topic="Machine Learning",
            material_type="note",
            description="Handling overfitting, class imbalance, precision-recall tradeoffs, and L1/L2 penalties.",
            content_text=(
                "Overfitting occurs when a model memorizes training noise and performs poorly on unseen test data. "
                "Recall measures the fraction of actual positive cases captured and is vital when false negatives are costly. "
                "L2 Ridge regularization penalizes the sum of squared weights to reduce model variance smoothly."
            ),
            uploaded_by=inst2.id,
            created_at=_ago(9),
        ),
        LearningMaterial(
            course_id=c_ds_viz.id,
            title="Dashboard Design & Chart Selection",
            topic="Visualization",
            material_type="note",
            description="Choosing useful charts, encoding data clearly, and building readable dashboards.",
            content_text=(
                "Data visualization turns numbers into clear visual patterns for decision making. "
                "Bar charts compare values across categories, while line charts show trends over time. "
                "Scatter plots reveal correlation and outliers between two numeric variables. "
                "A good dashboard shows the most important measures first and avoids misleading axes."
            ),
            uploaded_by=inst2.id,
            created_at=_ago(8),
        ),
        LearningMaterial(
            course_id=c_net.id,
            title="OSI Model, TCP/IP & Subnetting Basics",
            topic="Networking",
            material_type="note",
            description="Network layers, transport protocols, DNS, and IPv4 subnetting fundamentals.",
            content_text=(
                "The OSI model has seven layers: Physical, Data Link, Network, Transport, Session, Presentation, and Application. "
                "TCP is connection oriented and guarantees ordered reliable delivery with acknowledgements and retransmission. "
                "UDP is connectionless and has lower latency because it does not guarantee delivery. "
                "DNS translates human readable domain names into IP addresses. "
                "A subnet mask separates the network part from the host part of an IPv4 address."
            ),
            uploaded_by=inst3.id,
            created_at=_ago(7),
        ),
        LearningMaterial(
            course_id=c_cyber.id,
            title="CIA Triad, OWASP Risks & Secure Web Apps",
            topic="Cyber Security",
            material_type="note",
            description="Core security principles, common web attacks, and practical prevention controls.",
            content_text=(
                "The CIA triad stands for Confidentiality, Integrity, and Availability. "
                "Hashing is one way and fits password storage, while encryption is reversible and protects data in transit. "
                "SQL injection happens when untrusted input changes a database query, so use parameterized queries. "
                "Cross site scripting injects script into pages, so escape output and validate input. "
                "HTTPS with TLS protects data in transit between browser and server."
            ),
            uploaded_by=inst3.id,
            created_at=_ago(6),
        ),
    ]
    db.add_all(materials)
    db.flush()

    # 5. Assessments
    a_dbms_mid = Assessment(
        course_id=c_dbms.id,
        title="DBMS Midterm: SQL & Normalization",
        description="Tests relational querying, indexing behavior, and schema normalization up to BCNF.",
        duration_minutes=20,
        passing_percentage=50.0,
        status="published",
        results_released=True,
        due_date=_ahead(10),
        created_by=inst1.id,
        created_at=_ago(10),
    )
    a_dbms_tx = Assessment(
        course_id=c_dbms.id,
        title="MySQL Transactions & Indexing Quiz",
        description="Timed quiz covering isolation levels, ACID guarantees, and query optimization.",
        duration_minutes=15,
        passing_percentage=60.0,
        status="published",
        results_released=False,  # Demonstrates hidden correct answers rule!
        due_date=_ahead(6),
        created_by=inst1.id,
        created_at=_ago(3),
    )
    a_web_react = Assessment(
        course_id=c_web.id,
        title="React & Secure APIs Check",
        description="Evaluates React hooks, reconciliation keys, and FastAPI authentication flows.",
        duration_minutes=15,
        passing_percentage=50.0,
        status="published",
        results_released=True,
        due_date=_ahead(8),
        created_by=inst1.id,
        created_at=_ago(7),
    )
    a_dsa_quiz = Assessment(
        course_id=c_dsa.id,
        title="DSA Core Concepts Assessment",
        description="Graphs, complexity bounds, stacks, hash tables, and BST traversals.",
        duration_minutes=20,
        passing_percentage=50.0,
        status="published",
        results_released=True,
        due_date=_ahead(5),
        created_by=inst1.id,
        created_at=_ago(6),
    )
    a_dbms_draft = Assessment(
        course_id=c_dbms.id,
        title="AI-Generated Final Review (Draft)",
        description="Pending instructor approval of AI-drafted questions before students can see or take it.",
        duration_minutes=25,
        passing_percentage=50.0,
        status="draft",
        results_released=False,
        due_date=_ahead(14),
        created_by=inst1.id,
        created_at=_ago(1),
    )
    a_ml_quiz = Assessment(
        course_id=c_ml.id,
        title="Applied ML Concepts Check",
        description="Supervised learning, evaluation metrics, and regularization.",
        duration_minutes=15,
        passing_percentage=50.0,
        status="published",
        results_released=True,
        due_date=_ahead(9),
        created_by=inst2.id,
        created_at=_ago(8),
    )
    a_it_net = Assessment(
        course_id=c_net.id,
        title="Computer Networks Assessment",
        description="OSI layers, TCP and UDP, DNS, and basic networking concepts.",
        duration_minutes=15,
        passing_percentage=50.0,
        status="published",
        results_released=True,
        due_date=_ahead(9),
        created_by=inst3.id,
        created_at=_ago(5),
    )
    db.add_all([
        a_dbms_mid, a_dbms_tx, a_web_react, a_dsa_quiz, a_dbms_draft,
        a_ml_quiz, a_it_net,
    ])
    db.flush()

    def _add_questions(assessment: Assessment, course_id: int, items, reviewer_id: int, material_id=None):
        qs = []
        total = 0.0
        for item in items:
            marks = item.get("marks", 2.0)
            status = item.get("approval_status", "approved")
            q = Question(
                assessment_id=assessment.id,
                course_id=course_id,
                material_id=material_id,
                topic=item["topic"],
                difficulty=item["difficulty"],
                question_text=item["question_text"],
                option_a=item["a"],
                option_b=item["b"],
                option_c=item["c"],
                option_d=item["d"],
                correct_option=item["correct"],
                explanation=item["explanation"],
                marks=marks,
                is_ai_generated=item.get("ai", False),
                ai_source=item.get("ai_source"),
                approval_status=status,
                reviewed_by=reviewer_id if status != "pending" else None,
                reviewed_at=_ago(2) if status != "pending" else None,
            )
            db.add(q)
            qs.append(q)
            if status == "approved":
                total += marks
        assessment.total_marks = total
        db.flush()
        return qs

    q_dbms_mid = _add_questions(
        a_dbms_mid, c_dbms.id,
        [
            {"topic": "SQL", "difficulty": "easy", "ai": True, "ai_source": "Built-in NLP Engine",
             "question_text": "Which SQL clause filters aggregated groups after GROUP BY?",
             "a": "WHERE", "b": "HAVING", "c": "ORDER BY", "d": "LIMIT", "correct": "B",
             "explanation": "HAVING filters grouped aggregates, while WHERE filters rows before grouping."},
            {"topic": "SQL", "difficulty": "medium", "ai": False,
             "question_text": "Which join keeps every row from the left table and fills unmatched right columns with NULL?",
             "a": "INNER JOIN", "b": "RIGHT JOIN", "c": "LEFT JOIN", "d": "CROSS JOIN", "correct": "C",
             "explanation": "LEFT JOIN preserves all left-table rows regardless of matches."},
            {"topic": "SQL", "difficulty": "hard", "ai": True, "ai_source": "Built-in NLP Engine",
             "question_text": "Why does `WHERE YEAR(created_at) = 2026` prevent standard B-Tree index range scans in MySQL?",
             "a": "MySQL ignores WHERE on dates", "b": "Applying a function to an indexed column makes it non-SARGable", "c": "YEAR() converts rows to BLOBs", "d": "Only strings can be indexed", "correct": "B",
             "explanation": "Use a range condition (`created_at >= '2026-01-01' AND created_at < '2027-01-01'`) instead."},
            {"topic": "Normalization", "difficulty": "easy", "ai": False,
             "question_text": "First Normal Form (1NF) strictly requires:",
             "a": "No foreign keys", "b": "Atomic, indivisible attribute values", "c": "At least one JSON column", "d": "Exactly two candidate keys", "correct": "B",
             "explanation": "1NF eliminates repeating groups and multi-valued attributes."},
            {"topic": "Normalization", "difficulty": "medium", "ai": True, "ai_source": "Built-in NLP Engine",
             "question_text": "Moving a table from 1NF to 2NF eliminates which dependency?",
             "a": "Partial dependency on part of a composite primary key", "b": "Self-referencing dependency", "c": "Unique index dependency", "d": "Nullable column dependency", "correct": "A",
             "explanation": "2NF requires non-key attributes to depend on the entire primary key."},
            {"topic": "Normalization", "difficulty": "hard", "ai": True, "ai_source": "Built-in NLP Engine",
             "question_text": "In Boyce-Codd Normal Form (BCNF), for every non-trivial functional dependency X -> Y:",
             "a": "Y must be numeric", "b": "X must be a superkey", "c": "X must be nullable", "d": "Y must be a foreign key", "correct": "B",
             "explanation": "BCNF strengthens 3NF by requiring every determinant X to be a superkey."},
        ],
        inst1.id, materials[0].id,
    )

    _add_questions(
        a_dbms_tx, c_dbms.id,
        [
            {"topic": "Transactions", "difficulty": "easy",
             "question_text": "Which ACID property guarantees a failed transaction leaves no partial writes?",
             "a": "Atomicity", "b": "Durability", "c": "Availability", "d": "Partitioning", "correct": "A",
             "explanation": "Atomicity ensures all-or-nothing commit semantics."},
            {"topic": "Transactions", "difficulty": "medium",
             "question_text": "What is the default transaction isolation level in MySQL InnoDB?",
             "a": "READ UNCOMMITTED", "b": "READ COMMITTED", "c": "REPEATABLE READ", "d": "SERIALIZABLE", "correct": "C",
             "explanation": "InnoDB defaults to REPEATABLE READ using MVCC snapshots."},
            {"topic": "SQL", "difficulty": "medium",
             "question_text": "A composite index on (course_id, student_id) efficiently accelerates:",
             "a": "Queries filtering only on student_id", "b": "Queries filtering on course_id or (course_id, student_id)", "c": "Full table scans", "d": "DROP TABLE statements", "correct": "B",
             "explanation": "Leftmost prefix rule lets InnoDB use the index for (course_id) and (course_id, student_id)."},
        ],
        inst1.id, materials[2].id,
    )

    q_web_react = _add_questions(
        a_web_react, c_web.id,
        [
            {"topic": "React", "difficulty": "easy",
             "question_text": "Which hook persists local state and triggers re-renders on update?",
             "a": "useRef", "b": "useState", "c": "useId", "d": "useContext", "correct": "B",
             "explanation": "useState manages reactive component state."},
            {"topic": "React", "difficulty": "medium",
             "question_text": "Why do React list items require stable unique `key` props?",
             "a": "For SEO meta tags", "b": "To accurately reconcile added, moved, or removed elements", "c": "To encrypt props", "d": "To enable Tailwind classes", "correct": "B",
             "explanation": "Keys let React match DOM nodes cleanly across re-renders."},
            {"topic": "Authentication", "difficulty": "easy",
             "question_text": "How should user passwords be stored in MySQL?",
             "a": "Plaintext VARCHAR", "b": "Salted bcrypt hash", "c": "Base64 string", "d": "Inside localStorage", "correct": "B",
             "explanation": "Salted bcrypt hashes protect credentials against rainbow table and brute-force attacks."},
            {"topic": "Authentication", "difficulty": "medium",
             "question_text": "Where must role-based access control (RBAC) ALWAYS be enforced?",
             "a": "Only in React button visibility", "b": "On the backend API before querying or mutating data", "c": "Inside CSS media queries", "d": "In the README file", "correct": "B",
             "explanation": "Client checks are UX only; backend API checks enforce true security."},
        ],
        inst1.id, materials[3].id,
    )

    q_dsa_quiz = _add_questions(
        a_dsa_quiz, c_dsa.id,
        [
            {"topic": "Algorithms", "difficulty": "easy",
             "question_text": "What is the worst-case complexity of binary search on a sorted array?",
             "a": "O(1)", "b": "O(log n)", "c": "O(n)", "d": "O(n log n)", "correct": "B",
             "explanation": "Each step halves the remaining search interval."},
            {"topic": "Algorithms", "difficulty": "medium",
             "question_text": "Which traversal finds shortest paths in an unweighted graph?",
             "a": "DFS", "b": "BFS", "c": "Post-order", "d": "Selection Sort", "correct": "B",
             "explanation": "BFS visits nodes by increasing edge distance from the source."},
            {"topic": "Data Structures", "difficulty": "easy",
             "question_text": "Which order principle does a Stack follow?",
             "a": "FIFO", "b": "LIFO", "c": "Random", "d": "Sorted", "correct": "B",
             "explanation": "Stacks remove the most recently pushed item first."},
            {"topic": "Data Structures", "difficulty": "medium",
             "question_text": "Which BST traversal outputs keys in non-decreasing sorted order?",
             "a": "Pre-order", "b": "In-order", "c": "Post-order", "d": "Level-order", "correct": "B",
             "explanation": "In-order visits Left -> Root -> Right."},
        ],
        inst1.id, materials[5].id,
    )

    q_ml_quiz = _add_questions(
        a_ml_quiz, c_ml.id,
        [
            {"topic": "Machine Learning", "difficulty": "easy",
             "question_text": "What is overfitting in machine learning?",
             "a": "A model fits training data well but performs poorly on unseen data", "b": "A model trains too fast", "c": "A model has no parameters", "d": "A model uses only numeric data", "correct": "A",
             "explanation": "Overfitting means the model memorizes training noise and does not generalize."},
            {"topic": "Machine Learning", "difficulty": "easy",
             "question_text": "Which metric measures the fraction of actual positive cases captured by the model?",
             "a": "Precision", "b": "Recall", "c": "Accuracy", "d": "Learning rate", "correct": "B",
             "explanation": "Recall is true positives divided by all actual positive cases."},
            {"topic": "Regularization", "difficulty": "medium",
             "question_text": "What does L2 Ridge regularization add to the loss function?",
             "a": "The sum of squared weights", "b": "The sum of absolute weights", "c": "Random noise", "d": "More training epochs", "correct": "A",
             "explanation": "L2 adds a penalty on squared weights to reduce model variance."},
            {"topic": "Regularization", "difficulty": "medium",
             "question_text": "Why is regularization used in model training?",
             "a": "To increase model variance", "b": "To reduce overfitting and model variance", "c": "To remove all features", "d": "To replace the test set", "correct": "B",
             "explanation": "Regularization limits model complexity and helps generalization."},
        ],
        inst2.id, materials[7].id,
    )

    q_it_net = _add_questions(
        a_it_net, c_net.id,
        [
            {"topic": "Networking", "difficulty": "easy",
             "question_text": "How many layers are in the OSI reference model?",
             "a": "4", "b": "5", "c": "7", "d": "9", "correct": "C",
             "explanation": "The OSI model has seven layers, from Physical to Application."},
            {"topic": "Networking", "difficulty": "easy",
             "question_text": "Which transport protocol is connection oriented and reliable?",
             "a": "UDP", "b": "TCP", "c": "ICMP", "d": "ARP", "correct": "B",
             "explanation": "TCP uses acknowledgements and retransmission to guarantee ordered delivery."},
            {"topic": "Protocols", "difficulty": "medium",
             "question_text": "What is the main purpose of DNS?",
             "a": "Encrypt network traffic", "b": "Translate domain names into IP addresses", "c": "Assign MAC addresses", "d": "Compress files", "correct": "B",
             "explanation": "DNS resolves human readable domain names to IP addresses."},
            {"topic": "Protocols", "difficulty": "medium",
             "question_text": "Which protocol is connectionless and has lower latency than TCP?",
             "a": "UDP", "b": "TCP", "c": "SMTP", "d": "FTP", "correct": "A",
             "explanation": "UDP sends datagrams without connection setup or delivery guarantees."},
        ],
        inst3.id, materials[9].id,
    )

    # Draft assessment with PENDING AI-generated questions (showcases approval gate immediately!)
    _add_questions(
        a_dbms_draft, c_dbms.id,
        [
            {"topic": "SQL", "difficulty": "medium", "ai": True, "ai_source": "Built-in NLP Engine (Material-Grounded)",
             "approval_status": "pending",
             "question_text": "Which SQL command displays the actual execution timing and row counts of a query in MySQL 8?",
             "a": "DESCRIBE TABLE", "b": "EXPLAIN ANALYZE", "c": "SHOW STATUS", "d": "CHECK INDEX", "correct": "B",
             "explanation": "EXPLAIN ANALYZE executes the query and reports real timing and iterator row counts."},
            {"topic": "Normalization", "difficulty": "hard", "ai": True, "ai_source": "Built-in NLP Engine (Material-Grounded)",
             "approval_status": "pending",
             "question_text": "Which normal form specifically prevents transitive dependencies between non-key attributes?",
             "a": "1NF", "b": "2NF", "c": "3NF", "d": "UNF", "correct": "C",
             "explanation": "3NF ensures non-key attributes depend directly on candidate keys."},
        ],
        inst1.id, materials[0].id,
    )

    # 6. Helper to record real graded attempts (drives real SQL stats & <50% recommendations!)
    def _record_attempt(assessment: Assessment, student: User, questions, correct_mask, days_ago: int):
        started = _ago(days_ago, 1)
        submitted = started + timedelta(minutes=min(12, assessment.duration_minutes))
        expires = started + timedelta(minutes=assessment.duration_minutes)
        score = 0.0
        total = sum(q.marks for q in questions)
        wrong_map = {"A": "B", "B": "C", "C": "D", "D": "A"}

        att = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student.id,
            status="submitted",
            started_at=started,
            expires_at=expires,
            submitted_at=submitted,
            score=0.0,
            total_marks=total,
            percentage=0.0,
            passed=False,
        )
        db.add(att)
        db.flush()

        for q, is_right in zip(questions, correct_mask):
            chosen = q.correct_option if is_right else wrong_map[q.correct_option]
            awarded = q.marks if is_right else 0.0
            score += awarded
            db.add(AttemptAnswer(
                attempt_id=att.id,
                question_id=q.id,
                selected_option=chosen,
                is_correct=bool(is_right),
                marks_awarded=awarded,
            ))

        pct = round((score / total) * 100.0, 1) if total > 0 else 0.0
        att.score = score
        att.percentage = pct
        att.passed = pct >= assessment.passing_percentage
        db.flush()

    # Aarav (aarav.sharma@gmail.com):
    # - Strong in SQL (3/3 = 100%), WEAK in Normalization (1/3 = 33.3% -> <50% recommendation!)
    _record_attempt(a_dbms_mid, students[0], q_dbms_mid, [True, True, True, True, False, False], days_ago=6)
    # - React strong (2/2 = 100%), Authentication weak (0/2 = 0% -> <50% recommendation!)
    _record_attempt(a_web_react, students[0], q_web_react, [True, True, False, False], days_ago=4)
    # Notice: Aarav has NOT yet attempted a_dbms_tx (hidden results) or a_dsa_quiz (available to take live!)

    # Priya: high performer across all 3
    _record_attempt(a_dbms_mid, students[1], q_dbms_mid, [True, True, True, True, True, True], days_ago=5)
    _record_attempt(a_web_react, students[1], q_web_react, [True, True, True, False], days_ago=3)
    _record_attempt(a_dsa_quiz, students[1], q_dsa_quiz, [True, True, True, True], days_ago=2)

    # Rohan (IT): weak in Networking fundamentals
    _record_attempt(a_it_net, students[2], q_it_net, [False, False, False, True], days_ago=3)

    # Sneha (DS): weak in Regularization
    _record_attempt(a_ml_quiz, students[3], q_ml_quiz, [True, True, False, False], days_ago=4)

    # Karthik (CS): mixed
    _record_attempt(a_dbms_mid, students[4], q_dbms_mid, [True, True, False, False, False, False], days_ago=4)
    _record_attempt(a_web_react, students[4], q_web_react, [True, False, True, True], days_ago=2)

    # Nisha (DS): moderate ML, weak Regularization
    _record_attempt(a_ml_quiz, students[5], q_ml_quiz, [True, False, True, False], days_ago=3)

    # Generate personalized <50% learning recommendations for all students from real DB scores
    for s in students:
        sync_student_recommendations(db, s.id)

    db.commit()
    return True


def normalize_instructor_names(db: Session) -> int:
    """Remove 'Dr.' and 'Prof.' title tags from instructor names in old databases."""
    changed = 0
    for user in db.query(User).filter(User.role == "instructor").all():
        name = user.full_name or ""
        for prefix in ("Dr. ", "Prof. "):
            if name.startswith(prefix):
                user.full_name = name[len(prefix):].strip()
                changed += 1
                break
    if changed:
        db.commit()
    return changed
