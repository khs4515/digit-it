"""AI Question Generator with Live Gemini API + Built-in NLP/Domain Fallback.

Guarantees that evaluators NEVER need a personal API key:
- If GEMINI_API_KEY is configured, calls Google Gemini REST API for rich, context-aware MCQs.
- Otherwise (or if Gemini errors/times out), runs the built-in NLP & Domain Question Engine
  that extracts key concepts from uploaded learning materials or uses curated topic banks.
Every returned question is marked pending for mandatory instructor review & approval.
"""
import json
import random
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx
from app.config import settings


# Curated high-quality domain bank for instant, accurate fallback generation
DOMAIN_QUESTION_BANK: Dict[str, List[Dict[str, str]]] = {
    "sql": [
        {
            "difficulty": "easy",
            "question_text": "Which SQL clause is used to filter aggregated group results after a GROUP BY operation?",
            "option_a": "WHERE",
            "option_b": "HAVING",
            "option_c": "ORDER BY",
            "option_d": "DISTINCT",
            "correct_option": "B",
            "explanation": "HAVING filters groups created by GROUP BY, whereas WHERE filters individual rows before grouping.",
        },
        {
            "difficulty": "easy",
            "question_text": "Which join returns all rows from the left table and matched rows from the right table, filling unmatched right columns with NULL?",
            "option_a": "INNER JOIN",
            "option_b": "RIGHT JOIN",
            "option_c": "LEFT JOIN",
            "option_d": "CROSS JOIN",
            "correct_option": "C",
            "explanation": "LEFT JOIN (LEFT OUTER JOIN) preserves every row from the left table regardless of matches in the right table.",
        },
        {
            "difficulty": "medium",
            "question_text": "What is the primary purpose of a composite index on columns (A, B) in MySQL InnoDB?",
            "option_a": "Enforce foreign key integrity automatically",
            "option_b": "Accelerate queries filtering on A or both A and B using the leftmost prefix rule",
            "option_c": "Compress column B to reduce disk usage",
            "option_d": "Eliminate the need for a primary key",
            "correct_option": "B",
            "explanation": "MySQL B-Tree composite indexes follow the leftmost prefix rule, optimizing lookups on (A) and (A, B).",
        },
        {
            "difficulty": "medium",
            "question_text": "Which isolation level prevents both dirty reads and non-repeatable reads in MySQL InnoDB by default?",
            "option_a": "READ UNCOMMITTED",
            "option_b": "READ COMMITTED",
            "option_c": "REPEATABLE READ",
            "option_d": "SNAPSHOT OFF",
            "correct_option": "C",
            "explanation": "InnoDB defaults to REPEATABLE READ, using MVCC snapshots to avoid dirty and non-repeatable reads.",
        },
        {
            "difficulty": "hard",
            "question_text": "A query performs poorly due to a function call on an indexed column in WHERE: `WHERE YEAR(created_at) = 2026`. Which rewrite preserves index usage?",
            "option_a": "Add DISTINCT before SELECT",
            "option_b": "Use a half-open range filter: created_at >= '2026-01-01' AND created_at < '2027-01-01'",
            "option_c": "Replace WHERE with HAVING",
            "option_d": "Convert the table engine to MEMORY",
            "correct_option": "B",
            "explanation": "Wrapping indexed columns in functions makes predicates non-SARGable. A range filter lets MySQL perform an index range scan.",
        },
        {
            "difficulty": "hard",
            "question_text": "Which window function assigns consecutive ranks without gaps when ties occur?",
            "option_a": "RANK()",
            "option_b": "ROW_NUMBER()",
            "option_c": "DENSE_RANK()",
            "option_d": "NTILE()",
            "correct_option": "C",
            "explanation": "DENSE_RANK() assigns identical ranks to ties without skipping the next integer rank (e.g., 1, 1, 2).",
        },
    ],
    "normalization": [
        {
            "difficulty": "easy",
            "question_text": "A relation satisfies First Normal Form (1NF) when:",
            "option_a": "Every attribute contains only atomic, indivisible values",
            "option_b": "It has no foreign keys",
            "option_c": "It contains exactly three columns",
            "option_d": "All columns are numeric",
            "correct_option": "A",
            "explanation": "1NF forbids repeating groups and multi-valued attributes, ensuring atomic cell values.",
        },
        {
            "difficulty": "medium",
            "question_text": "Which dependency violation must be eliminated to move a table from 1NF to Second Normal Form (2NF)?",
            "option_a": "Partial dependency on part of a composite primary key",
            "option_b": "Self-referencing foreign key",
            "option_c": "Nullable non-key column",
            "option_d": "Duplicate table aliases",
            "correct_option": "A",
            "explanation": "2NF requires every non-key attribute to be fully functionally dependent on the entire primary key.",
        },
        {
            "difficulty": "medium",
            "question_text": "Third Normal Form (3NF) removes which type of anomaly-causing dependency?",
            "option_a": "Atomic dependency",
            "option_b": "Transitive dependency between non-key attributes",
            "option_c": "Primary key dependency",
            "option_d": "Referential dependency",
            "correct_option": "B",
            "explanation": "In 3NF, non-key attributes must depend directly on candidate keys rather than on other non-key attributes.",
        },
        {
            "difficulty": "hard",
            "question_text": "How does Boyce-Codd Normal Form (BCNF) strengthen 3NF?",
            "option_a": "It forbids more than one table per schema",
            "option_b": "For every non-trivial functional dependency X -> Y, X must be a superkey",
            "option_c": "It requires denormalizing frequently joined tables",
            "option_d": "It removes all composite keys from the schema",
            "correct_option": "B",
            "explanation": "BCNF is stricter than 3NF: every determinant in a non-trivial FD must be a superkey, even when Y is a prime attribute.",
        },
    ],
    "python": [
        {
            "difficulty": "easy",
            "question_text": "Which Python data structure is immutable and preserves insertion order?",
            "option_a": "list",
            "option_b": "set",
            "option_c": "tuple",
            "option_d": "dict",
            "correct_option": "C",
            "explanation": "Tuples are ordered, immutable sequences in Python, making them hashable when containing hashable items.",
        },
        {
            "difficulty": "medium",
            "question_text": "What is the key memory advantage of a Python generator expression over a list comprehension?",
            "option_a": "Generators sort elements automatically",
            "option_b": "Generators yield items lazily one at a time instead of allocating the full list in memory",
            "option_c": "Generators allow random index assignment",
            "option_d": "Generators bypass Python syntax checks",
            "correct_option": "B",
            "explanation": "Lazy evaluation keeps memory usage O(1) for streaming large datasets compared to materializing a full list.",
        },
        {
            "difficulty": "medium",
            "question_text": "In FastAPI, what does declaring a parameter with `Depends(get_db)` achieve?",
            "option_a": "Compiles the route to C++",
            "option_b": "Injects a scoped database session and runs cleanup automatically after the request",
            "option_c": "Caches the HTTP response permanently",
            "option_d": "Disables CORS validation for that route",
            "correct_option": "B",
            "explanation": "FastAPI dependency injection manages setup and teardown cleanly for generator dependencies like SQLAlchemy sessions.",
        },
        {
            "difficulty": "hard",
            "question_text": "Which statement accurately describes Python's Global Interpreter Lock (GIL) in CPython?",
            "option_a": "It prevents multithreading for I/O-bound tasks entirely",
            "option_b": "It allows only one thread to execute Python bytecode at a time per interpreter process",
            "option_c": "It disables async/await event loops",
            "option_d": "It is enforced only during file writes",
            "correct_option": "B",
            "explanation": "The GIL protects CPython memory management by serializing bytecode execution, though threads release it during blocking I/O.",
        },
    ],
    "react": [
        {
            "difficulty": "easy",
            "question_text": "Which React hook is designed for managing local component state in functional components?",
            "option_a": "useEffect",
            "option_b": "useState",
            "option_c": "useRef",
            "option_d": "useMemo",
            "correct_option": "B",
            "explanation": "useState stores state values across renders and triggers re-renders when updated via its setter.",
        },
        {
            "difficulty": "medium",
            "question_text": "Why should items rendered via `.map()` in React include a stable unique `key` prop?",
            "option_a": "To encrypt DOM attributes",
            "option_b": "To help React's reconciliation algorithm accurately match changed, added, or removed items",
            "option_c": "To automatically apply CSS Grid styling",
            "option_d": "To expose array indices in the browser URL",
            "correct_option": "B",
            "explanation": "Stable keys prevent unnecessary re-mounts and state mix-ups when list elements are reordered or filtered.",
        },
        {
            "difficulty": "medium",
            "question_text": "What happens if an async timer `setInterval` created inside `useEffect` lacks a cleanup function?",
            "option_a": "It pauses automatically when the tab closes",
            "option_b": "It can cause duplicate intervals, memory leaks, or state updates after unmount",
            "option_c": "React converts it into a synchronous loop",
            "option_d": "Vite removes it during production build",
            "correct_option": "B",
            "explanation": "Returning `() => clearInterval(id)` guarantees old timers are disposed before re-running the effect or unmounting.",
        },
        {
            "difficulty": "hard",
            "question_text": "When using `React.memo` on a child component, which pattern commonly defeats memoization on every parent render?",
            "option_a": "Passing a primitive string prop",
            "option_b": "Passing an inline object literal or un-memoized callback function as a prop",
            "option_c": "Using semantic HTML tags inside the child",
            "option_d": "Exporting the component as default",
            "correct_option": "B",
            "explanation": "Inline objects/functions get new references on every render, causing shallow prop comparison to fail unless wrapped in useMemo/useCallback.",
        },
    ],
    "algorithms": [
        {
            "difficulty": "easy",
            "question_text": "What is the worst-case time complexity of binary search on a sorted array of n elements?",
            "option_a": "O(1)",
            "option_b": "O(log n)",
            "option_c": "O(n)",
            "option_d": "O(n log n)",
            "correct_option": "B",
            "explanation": "Binary search halves the remaining search space on each comparison, leading to logarithmic time O(log n).",
        },
        {
            "difficulty": "medium",
            "question_text": "Which graph traversal algorithm guarantees finding the shortest path in an unweighted graph?",
            "option_a": "Depth-First Search (DFS)",
            "option_b": "Breadth-First Search (BFS)",
            "option_c": "Topological Sort",
            "option_d": "Pre-order Traversal",
            "correct_option": "B",
            "explanation": "BFS explores vertices level by level in increasing distance from the source, guaranteeing shortest paths for equal edge weights.",
        },
        {
            "difficulty": "medium",
            "question_text": "Which data structure best implements a priority queue for Dijkstra's shortest path algorithm?",
            "option_a": "Stack",
            "option_b": "Min-Heap",
            "option_c": "Linked List",
            "option_d": "Circular Queue",
            "correct_option": "B",
            "explanation": "A min-heap retrieves the smallest tentative distance vertex in O(log V) time.",
        },
        {
            "difficulty": "hard",
            "question_text": "Why does standard Dijkstra's algorithm fail when a graph contains negative edge weights?",
            "option_a": "Heaps cannot store negative integers",
            "option_b": "It greedily finalizes a vertex distance assuming later paths cannot reduce it",
            "option_c": "Adjacency lists skip negative edges",
            "option_d": "It always enters an infinite recursion",
            "correct_option": "B",
            "explanation": "Once a vertex is popped as settled, a negative edge discovered later can yield a shorter path, violating Dijkstra's greedy invariant.",
        },
    ],
    "data structures": [
        {
            "difficulty": "easy",
            "question_text": "Which principle governs element removal in a standard Stack?",
            "option_a": "FIFO (First-In, First-Out)",
            "option_b": "LIFO (Last-In, First-Out)",
            "option_c": "Priority Order",
            "option_d": "Sorted Key Order",
            "correct_option": "B",
            "explanation": "A stack pushes and pops from the same top end, following Last-In, First-Out order.",
        },
        {
            "difficulty": "medium",
            "question_text": "What is the average-case lookup time complexity of a well-sized Hash Table with a uniform hash function?",
            "option_a": "O(1)",
            "option_b": "O(log n)",
            "option_c": "O(n)",
            "option_d": "O(n^2)",
            "correct_option": "A",
            "explanation": "Direct bucket addressing gives constant O(1) expected time for lookup, insert, and delete operations.",
        },
        {
            "difficulty": "hard",
            "question_text": "Which traversal of a Binary Search Tree (BST) always visits nodes in non-decreasing sorted order?",
            "option_a": "Pre-order",
            "option_b": "In-order",
            "option_c": "Post-order",
            "option_d": "Level-order",
            "correct_option": "B",
            "explanation": "In-order traversal visits Left subtree -> Root -> Right subtree, matching the BST ordering property.",
        },
    ],
    "machine learning": [
        {
            "difficulty": "easy",
            "question_text": "Which situation describes overfitting in a supervised learning model?",
            "option_a": "Low accuracy on both training and test sets",
            "option_b": "Very high training accuracy but poor generalization on unseen test data",
            "option_c": "Identical training and validation loss",
            "option_d": "Fast convergence with few parameters",
            "correct_option": "B",
            "explanation": "Overfitting happens when a model memorizes training noise rather than learning generalizable patterns.",
        },
        {
            "difficulty": "medium",
            "question_text": "Which evaluation metric is most informative when false negatives are costly in an imbalanced binary classification problem?",
            "option_a": "Raw accuracy",
            "option_b": "Recall (Sensitivity)",
            "option_c": "R-squared",
            "option_d": "Mean Squared Error",
            "correct_option": "B",
            "explanation": "Recall measures TP / (TP + FN), highlighting how many actual positive cases the model correctly captured.",
        },
        {
            "difficulty": "hard",
            "question_text": "What does L2 (Ridge) regularization add to the loss function to reduce model variance?",
            "option_a": "The sum of absolute values of weights",
            "option_b": "A penalty proportional to the sum of squared weights",
            "option_c": "Random Gaussian noise to target labels",
            "option_d": "Extra hidden layers during inference",
            "correct_option": "B",
            "explanation": "L2 penalizes large weight magnitudes smoothly via lambda * sum(w_i^2), encouraging smaller distributed weights.",
        },
    ],
    "networking": [
        {
            "difficulty": "easy",
            "question_text": "Which OSI model layer is responsible for logical addressing and routing of packets between networks?",
            "option_a": "Data Link Layer",
            "option_b": "Network Layer",
            "option_c": "Transport Layer",
            "option_d": "Session Layer",
            "correct_option": "B",
            "explanation": "Layer 3 (Network) handles logical addressing such as IP and determines paths between networks.",
        },
        {
            "difficulty": "easy",
            "question_text": "Which transport protocol provides reliable, ordered delivery using acknowledgements and retransmission?",
            "option_a": "UDP",
            "option_b": "ICMP",
            "option_c": "TCP",
            "option_d": "ARP",
            "correct_option": "C",
            "explanation": "TCP uses sequence numbers, acknowledgements, and retransmission to guarantee ordered and reliable delivery.",
        },
        {
            "difficulty": "medium",
            "question_text": "How many usable host addresses are in an IPv4 /26 subnet?",
            "option_a": "30",
            "option_b": "62",
            "option_c": "64",
            "option_d": "126",
            "correct_option": "B",
            "explanation": "A /26 subnet has 64 addresses; removing network and broadcast addresses leaves 62 usable hosts.",
        },
        {
            "difficulty": "medium",
            "question_text": "What is the main role of DNS in computer networks?",
            "option_a": "Assign IP addresses to hosts automatically",
            "option_b": "Translate human-readable domain names into IP addresses",
            "option_c": "Encrypt traffic between routers",
            "option_d": "Detect duplicate MAC addresses on a LAN",
            "correct_option": "B",
            "explanation": "DNS resolves domain names such as example.com into the IP addresses used for routing.",
        },
        {
            "difficulty": "hard",
            "question_text": "Why does a Layer 2 switch limit broadcast traffic while a router limits it further?",
            "option_a": "Switches forward broadcasts to all ports in the VLAN; routers do not forward broadcasts by default",
            "option_b": "Switches discard all broadcasts immediately",
            "option_c": "Routers convert broadcasts into multicast packets",
            "option_d": "Switches use IP addresses to filter broadcasts",
            "correct_option": "A",
            "explanation": "Broadcast domains end at VLANs and routed interfaces; switches flood broadcasts within a VLAN, while routers isolate broadcast domains.",
        },
        {
            "difficulty": "hard",
            "question_text": "What is the key difference between hop-by-hop routing with RIP and link-state routing with OSPF?",
            "option_a": "RIP uses a full topology map while OSPF uses only neighbor counts",
            "option_b": "OSPF builds a full topology map and runs Dijkstra, while RIP uses distance-vector updates based on hop count",
            "option_c": "RIP supports larger networks than OSPF by default",
            "option_d": "Both protocols avoid exchanging routing information",
            "correct_option": "B",
            "explanation": "OSPF is a link-state protocol that floods link information and computes shortest paths with Dijkstra; RIP is a distance-vector protocol limited to 15 hops.",
        },
    ],
    "cyber security": [
        {
            "difficulty": "easy",
            "question_text": "Which element of the CIA triad ensures that data is not modified without authorization?",
            "option_a": "Confidentiality",
            "option_b": "Integrity",
            "option_c": "Availability",
            "option_d": "Non-repudiation",
            "correct_option": "B",
            "explanation": "Integrity protects data from unauthorized changes and guarantees that it is accurate and complete.",
        },
        {
            "difficulty": "easy",
            "question_text": "Which security control protects against SQL injection in a web application?",
            "option_a": "Parameterized queries (prepared statements)",
            "option_b": "Client-side JavaScript validation only",
            "option_c": "Hiding the database server name",
            "option_d": "Increasing the session timeout",
            "correct_option": "A",
            "explanation": "Parameterized queries separate SQL code from user data, which prevents injected input from changing the query logic.",
        },
        {
            "difficulty": "medium",
            "question_text": "Why is a slow salted password hash such as bcrypt preferred over SHA-256 for storing passwords?",
            "option_a": "bcrypt produces shorter output",
            "option_b": "bcrypt is reversible for administrators",
            "option_c": "bcrypt is intentionally slow and adds a unique salt per password, which makes brute-force and rainbow-table attacks harder",
            "option_d": "SHA-256 is not allowed for any integrity checks",
            "correct_option": "C",
            "explanation": "A unique salt prevents precomputed rainbow tables, and a tunable work factor makes offline guessing expensive for attackers.",
        },
        {
            "difficulty": "medium",
            "question_text": "Which security measure best reduces the impact of a stored XSS vulnerability?",
            "option_a": "Storing plain-text passwords",
            "option_b": "Escaping output and applying a strict Content Security Policy",
            "option_c": "Sharing session cookies across all domains",
            "option_d": "Disabling HTTPS to speed up rendering",
            "correct_option": "B",
            "explanation": "Output encoding stops script injection, and a strict CSP limits what injected scripts can execute.",
        },
        {
            "difficulty": "hard",
            "question_text": "In the OWASP Top 10, what does a broken access control flaw typically allow an attacker to do?",
            "option_a": "Access resources or actions beyond their intended permissions",
            "option_b": "Only read public static files",
            "option_c": "Improve application performance",
            "option_d": "Automatically patch vulnerable libraries",
            "correct_option": "A",
            "explanation": "Broken access control lets users act outside their permissions, for example by changing an object ID or calling admin functions without proper checks.",
        },
        {
            "difficulty": "hard",
            "question_text": "What is the main purpose of a digital signature on a message?",
            "option_a": "To encrypt the message body for confidentiality",
            "option_b": "To prove authenticity and integrity using the sender's private key",
            "option_c": "To compress the message before sending",
            "option_d": "To hide the sender's identity",
            "correct_option": "B",
            "explanation": "A digital signature verifies the signer's identity and proves the message was not altered after signing.",
        },
    ],
    "visualization": [
        {
            "difficulty": "easy",
            "question_text": "Which chart type best shows the trend of a metric over continuous time?",
            "option_a": "Line chart",
            "option_b": "Pie chart",
            "option_c": "Treemap",
            "option_d": "Radar chart",
            "correct_option": "A",
            "explanation": "A line chart places time on the horizontal axis, which makes trends and changes easy to read.",
        },
        {
            "difficulty": "easy",
            "question_text": "Which chart should you use to compare parts of a whole across only a few categories?",
            "option_a": "Donut or pie chart",
            "option_b": "Scatter plot",
            "option_c": "Histogram",
            "option_d": "Gantt chart",
            "correct_option": "A",
            "explanation": "Pie and donut charts show part-to-whole proportions clearly when categories are few.",
        },
        {
            "difficulty": "medium",
            "question_text": "Why must a bar chart of counts start its value axis at zero?",
            "option_a": "It is only a style preference with no effect",
            "option_b": "Truncating the axis distorts the visual ratio between bar lengths and exaggerates differences",
            "option_c": "It makes the chart render faster",
            "option_d": "It prevents labels from overlapping",
            "correct_option": "B",
            "explanation": "Bar length encodes value, so a non-zero baseline exaggerates differences and misleads readers.",
        },
        {
            "difficulty": "medium",
            "question_text": "Which visual encoding is the most accurate for quantitative comparison?",
            "option_a": "Color hue",
            "option_b": "Position on a common scale",
            "option_c": "Area of a decorative icon",
            "option_d": "3D perspective depth",
            "correct_option": "B",
            "explanation": "Position on a shared axis gives the most accurate reading, while color and area are better for grouping or ranking.",
        },
        {
            "difficulty": "hard",
            "question_text": "A dashboard shows a dual y-axis chart. Why is this often flagged as misleading?",
            "option_a": "It always uses too many colors",
            "option_b": "The independent axis scales can be adjusted to imply or hide correlations between series",
            "option_c": "Dual axes are not supported by charting tools",
            "option_d": "It removes the need for a legend",
            "correct_option": "B",
            "explanation": "Because each series uses its own scale, choosing axis limits can create a false impression of relationship.",
        },
    ],
    "transactions": [
        {
            "difficulty": "easy",
            "question_text": "Which property of ACID ensures that a transaction is applied completely or not at all?",
            "option_a": "Atomicity",
            "option_b": "Consistency",
            "option_c": "Isolation",
            "option_d": "Durability",
            "correct_option": "A",
            "explanation": "Atomicity treats all statements in a transaction as one unit: either all succeed or all are rolled back.",
        },
        {
            "difficulty": "medium",
            "question_text": "What is a deadlock in database transactions?",
            "option_a": "Two transactions each hold a lock the other needs and wait for each other forever",
            "option_b": "A transaction that commits too quickly",
            "option_c": "A query that returns too many rows",
            "option_d": "A backup that runs during normal traffic",
            "correct_option": "A",
            "explanation": "In a deadlock, each transaction holds a resource and waits for a resource held by the other, so neither can proceed without intervention.",
        },
        {
            "difficulty": "medium",
            "question_text": "What does the COMMIT statement do in a database transaction?",
            "option_a": "Undoes all changes made in the transaction",
            "option_b": "Permanently saves all changes made in the transaction",
            "option_c": "Deletes the transaction log",
            "option_d": "Starts a new transaction automatically",
            "correct_option": "B",
            "explanation": "COMMIT makes the transaction's changes durable and visible to other sessions.",
        },
        {
            "difficulty": "hard",
            "question_text": "Which isolation level can still experience phantom reads?",
            "option_a": "SERIALIZABLE",
            "option_b": "REPEATABLE READ in standard SQL",
            "option_c": "Snapshot isolation always prevents all anomalies",
            "option_d": "None of the isolation levels",
            "correct_option": "B",
            "explanation": "In standard SQL, REPEATABLE READ prevents non-repeatable reads but can still allow new rows (phantoms) to appear in range queries.",
        },
    ],
    "authentication": [
        {
            "difficulty": "easy",
            "question_text": "What is the main purpose of a JSON Web Token (JWT) in an API?",
            "option_a": "To store database tables",
            "option_b": "To carry signed user claims for stateless authentication",
            "option_c": "To compress images in responses",
            "option_d": "To replace HTTPS certificates",
            "correct_option": "B",
            "explanation": "A JWT is a signed token that carries claims such as user ID and role so the server can verify requests without a server session lookup.",
        },
        {
            "difficulty": "medium",
            "question_text": "Why should access tokens be short-lived with refresh tokens used for renewal?",
            "option_a": "To reduce the damage if an access token is stolen",
            "option_b": "Because JWTs cannot be signed",
            "option_c": "To make login slower",
            "option_d": "To avoid using HTTPS",
            "correct_option": "A",
            "explanation": "A short expiry limits the window in which a stolen access token can be used; refresh tokens can be revoked.",
        },
        {
            "difficulty": "medium",
            "question_text": "Which attack does multi-factor authentication primarily reduce?",
            "option_a": "Account takeover after a password is leaked or guessed",
            "option_b": "Cross-site scripting in the frontend",
            "option_c": "SQL injection in search fields",
            "option_d": "Denial of service on the network",
            "correct_option": "A",
            "explanation": "MFA requires a second factor beyond the password, so knowing or guessing the password alone is not enough to sign in.",
        },
        {
            "difficulty": "hard",
            "question_text": "Why must a JWT secret key be kept private on the server?",
            "option_a": "Anyone with the key can forge valid tokens for any user",
            "option_b": "The key is only used for logging",
            "option_c": "Tokens are encrypted with it and cannot be read without it",
            "option_d": "The key is public by design",
            "correct_option": "A",
            "explanation": "HMAC-signed tokens are verified with the secret key; exposing it lets an attacker sign tokens with arbitrary claims.",
        },
    ],
}

SUBJECT_TOPICS = [
    (
        ("database", "dbms", "sql", "relational"),
        ["SQL", "Normalization", "Transactions", "Indexing", "ER Modeling", "ACID & Isolation"],
    ),
    (
        ("networking", "computer networks", "tcp/ip", "subnetting"),
        ["Networking", "OSI Model", "TCP/IP", "DNS", "IPv4 & Subnetting", "Routing & Switching"],
    ),
    (
        ("cyber", "security fundamentals", "information security"),
        ["Cyber Security", "CIA Triad", "OWASP Top 10", "Encryption & Hashing", "Web Application Security", "Network Security"],
    ),
    (
        ("visualization", "dashboard", "data viz"),
        ["Visualization", "Chart Selection", "Visual Encoding", "Dashboard Design", "Data Storytelling", "Misleading Graphs"],
    ),
    (
        ("web", "full-stack", "react", "frontend", "api", "javascript"),
        ["React", "JavaScript", "FastAPI", "REST API", "Authentication", "CSS & UI"],
    ),
    (
        ("data structures", "algorithm", "dsa"),
        ["Algorithms", "Data Structures", "Arrays & Lists", "Stacks & Queues", "Trees", "Graphs", "Hashing", "Complexity Analysis"],
    ),
    (
        ("machine learning", "data science", "deep learning", "artificial intelligence"),
        ["Machine Learning", "Supervised Learning", "Evaluation Metrics", "Regularization", "Feature Engineering", "Overfitting"],
    ),
]

DEFAULT_SUBJECT_TOPICS = ["Core Concepts", "Fundamentals", "Problem Solving", "Applications"]

GENERIC_TOPIC_WORDS = {
    "assessment", "quiz", "test", "exam", "midterm", "final", "review",
    "draft", "core", "concepts", "concept", "introduction", "intro",
    "fundamentals", "basics", "check", "module", "unit", "part",
    "paper", "questions", "question", "practice", "assignment", "project",
    "lab", "pending", "instructor", "approval", "generated", "students",
    "student", "take", "course", "secure", "hooks", "keys", "flows",
}


def get_subject_topics(course_title: str, course_code: str = "") -> List[str]:
    """Return subject-wise topic focus options for a course."""
    haystack = f"{course_title} {course_code}".lower()
    topics: List[str] = []
    for keywords, subject_topics in SUBJECT_TOPICS:
        if any(k in haystack for k in keywords):
            for topic in subject_topics:
                if topic not in topics:
                    topics.append(topic)
    return topics or list(DEFAULT_SUBJECT_TOPICS)


def _topic_words(text: str) -> List[str]:
    return [
        w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
        if len(w) >= 2 and w not in GENERIC_TOPIC_WORDS and not w.isdigit()
    ]


def get_assessment_topics(
    assessment_title: str,
    assessment_description: Optional[str],
    subject_topics: List[str],
    existing_topics: Optional[List[str]] = None,
) -> List[str]:
    """Return topic focus options for one target assessment.

    Topics are based on the assessment title/description and on topics already
    present in this assessment. Subject topics are used as a fallback.
    """
    blob = f" {assessment_title or ''} {assessment_description or ''} ".lower()
    text_words = _topic_words(f"{assessment_title or ''} {assessment_description or ''}")

    def _matches(topic: str) -> bool:
        for word in _topic_words(topic):
            if len(word) < 3:
                continue
            if re.search(rf"\b{re.escape(word)}s?\b", blob):
                return True
            # The assessment can give the stem, e.g. "hash tables" -> "Hashing".
            if len(word) >= 5 and any(len(tw) >= 4 and word.startswith(tw) for tw in text_words):
                return True
        return False

    topics: List[str] = []

    def _add(topic: str) -> None:
        clean = (topic or "").strip()
        if clean and clean not in topics:
            topics.append(clean)

    for topic in existing_topics or []:
        _add(topic)

    matched = [t for t in subject_topics if _matches(t)]
    if matched:
        for topic in matched:
            _add(topic)
    else:
        for topic in subject_topics:
            _add(topic)

    if not topics:
        topics = list(DEFAULT_SUBJECT_TOPICS)
    return topics


STOP_WORDS = {
    "the", "and", "for", "that", "this", "with", "from", "into", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "will", "would", "should", "could",
    "their", "there", "these", "those", "when", "where", "which", "while", "about",
    "using", "used", "more", "most", "such", "than", "then", "also", "only", "very",
    "over", "each", "both", "between", "through", "before", "after", "under", "during",
    "because", "within", "without", "been", "being", "must", "does", "makes", "make",
}


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _extract_material_questions(
    material_text: str,
    topic: str,
    difficulty: str,
    count: int,
) -> List[Dict[str, str]]:
    """Lightweight deterministic NLP question builder grounded in actual learning material text."""
    text = _clean_text(material_text)
    if len(text) < 40:
        return []

    raw_sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    sentences = [s.strip() for s in raw_sentences if 45 <= len(s.strip()) <= 240]
    if not sentences:
        return []

    # Build a vocabulary pool of key technical terms for plausible distractors
    words = re.findall(r"\b[A-Za-z][A-Za-z0-9_\-]{3,}\b", text)
    freq: Dict[str, int] = {}
    for w in words:
        lw = w.lower()
        if lw not in STOP_WORDS and not lw.isdigit():
            freq[w] = freq.get(w, 0) + 1
    vocab = [w for w, _ in sorted(freq.items(), key=lambda x: (-x[1], -len(x[0])))]

    if len(vocab) < 6:
        return []

    generated: List[Dict[str, str]] = []
    used_sentences = set()

    for sent in sentences:
        if len(generated) >= count:
            break
        if sent in used_sentences:
            continue

        # Look for "Term is/are/refers to/means/uses/helps ..." definition-style sentences
        def_match = re.match(
            r"^([A-Z][A-Za-z0-9\s_\-()]{2,38}?)\s+(?:is|are|refers to|means|represents|enables|prevents|provides|uses)\s+(.+)$",
            sent,
        )
        if def_match:
            term = def_match.group(1).strip()
            definition = def_match.group(2).rstrip(".").strip()
            if 15 <= len(definition) <= 180 and len(term.split()) <= 5:
                distractors = [v for v in vocab if v.lower() not in term.lower() and len(v) >= 4]
                random.shuffle(distractors)
                if len(distractors) >= 3:
                    opts = [term] + distractors[:3]
                    random.shuffle(opts)
                    correct_idx = opts.index(term)
                    labels = ["A", "B", "C", "D"]
                    generated.append({
                        "difficulty": difficulty,
                        "question_text": f"Based on the course material for {topic}, which concept {def_match.group(0).split(term, 1)[1].strip()}?",
                        "option_a": opts[0],
                        "option_b": opts[1],
                        "option_c": opts[2],
                        "option_d": opts[3],
                        "correct_option": labels[correct_idx],
                        "explanation": f"Directly from the learning material: \"{sent}\"",
                    })
                    used_sentences.add(sent)
                    continue

        # Otherwise create a targeted fill-in-the-blank conceptual MCQ from a key term in the sentence
        candidates = [w for w in vocab if re.search(rf"\b{re.escape(w)}\b", sent) and len(w) >= 5]
        if not candidates:
            continue
        target = candidates[0]
        distractors = [w for w in vocab if w.lower() != target.lower() and w.lower() not in sent.lower()]
        random.shuffle(distractors)
        if len(distractors) < 3:
            continue

        blanked = re.sub(rf"\b{re.escape(target)}\b", "________", sent, count=1)
        opts = [target] + distractors[:3]
        random.shuffle(opts)
        labels = ["A", "B", "C", "D"]
        generated.append({
            "difficulty": difficulty,
            "question_text": f"Complete the following statement from the {topic} learning material:\n\"{blanked}\"",
            "option_a": opts[0],
            "option_b": opts[1],
            "option_c": opts[2],
            "option_d": opts[3],
            "correct_option": labels[opts.index(target)],
            "explanation": f"In the uploaded notes, the correct term is \"{target}\": {sent}",
        })
        used_sentences.add(sent)

    return generated


def _build_generic_topic_questions(topic: str, difficulty: str, needed: int) -> List[Dict[str, str]]:
    """Generate clean conceptual MCQs tailored to any arbitrary topic when bank & notes run short."""
    t = topic.strip() or "Core Concepts"
    templates = [
        {
            "difficulty": difficulty,
            "question_text": f"What is the most effective first step when designing a reliable solution using {t}?",
            "option_a": f"Clearly define requirements, constraints, and expected outcomes for {t}",
            "option_b": "Skip validation and deploy immediately to production",
            "option_c": "Ignore edge cases until users report failures",
            "option_d": "Avoid documenting assumptions or interfaces",
            "correct_option": "A",
            "explanation": f"Well-scoped requirements and constraints guide sound architecture and testing decisions in {t}.",
        },
        {
            "difficulty": difficulty,
            "question_text": f"Which practice most improves maintainability and debugging when applying {t} in a team project?",
            "option_a": "Modularizing logic, writing clear documentation, and adding automated tests",
            "option_b": "Embedding all logic inside a single un-commented file",
            "option_c": "Hardcoding secrets and environment-specific paths",
            "option_d": "Removing error handling to reduce line count",
            "correct_option": "A",
            "explanation": f"Modular design, tests, and clear docs let teams evolve and troubleshoot {t} implementations safely.",
        },
        {
            "difficulty": difficulty,
            "question_text": f"When evaluating performance in a {t} workflow, which approach produces the most trustworthy metrics?",
            "option_a": "Estimating numbers informally without measuring",
            "option_b": "Measuring against realistic workloads and actual recorded baseline data",
            "option_c": "Testing only a single trivial input once",
            "option_d": "Ignoring latency and error rates completely",
            "correct_option": "B",
            "explanation": f"Evidence-based benchmarking with realistic data accurately identifies bottlenecks in {t}.",
        },
        {
            "difficulty": difficulty,
            "question_text": f"Why is separating concerns important when integrating {t} into a full-stack system?",
            "option_a": "It prevents independent testing of components",
            "option_b": "It isolates failures, simplifies changes, and clarifies responsibilities across layers",
            "option_c": "It increases coupling between database and UI layers",
            "option_d": "It eliminates the need for version control",
            "correct_option": "B",
            "explanation": f"Clear layer boundaries keep {t} logic reusable, testable, and resilient to future changes.",
        },
        {
            "difficulty": difficulty,
            "question_text": f"Which edge-case check is essential before finalizing an implementation centered on {t}?",
            "option_a": "Validating empty, boundary, duplicate, and unauthorized inputs",
            "option_b": "Assuming all external inputs are perfectly formatted",
            "option_c": "Disabling server-side validation once frontend checks exist",
            "option_d": "Ignoring concurrency and repeat submissions",
            "correct_option": "A",
            "explanation": f"Defensive validation protects {t} features against unexpected inputs, duplicates, and security risks.",
        },
    ]
    return templates[:needed]


SUBJECT_BANK_KEYS = [
    (("database", "dbms", "sql", "relational"), ["sql", "normalization", "transactions"]),
    (("networking", "computer networks", "tcp/ip", "subnetting"), ["networking"]),
    (("cyber", "security fundamentals", "information security"), ["cyber security", "authentication"]),
    (("visualization", "dashboard", "data viz"), ["visualization"]),
    (("web", "full-stack", "react", "frontend", "api", "javascript"), ["react", "authentication"]),
    (("data structures", "algorithm", "dsa"), ["algorithms", "data structures"]),
    (("machine learning", "data science", "deep learning", "artificial intelligence"), ["machine learning"]),
]

QUESTION_STEM_VARIANTS = [
    "{question}",
    "In {subject}: {question}",
    "Subject focus ({subject}) - {question}",
    "{question} Choose the best answer for {subject}.",
    "{subject} check: {question}",
]


def normalize_question_text(text: str) -> str:
    """Normalize question text so repeats are detected across wording noise."""
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _resolve_subject(course_title: str, course_code: str = "", topic: str = "") -> Tuple[str, List[str]]:
    """Return (subject label, allowed bank keys) for the selected subject only."""
    haystack = f"{course_title} {course_code}".lower()
    label = (course_title or topic or "General Subject").strip()
    bank_keys: List[str] = []
    for keywords, keys in SUBJECT_BANK_KEYS:
        if any(k in haystack for k in keywords):
            bank_keys.extend(keys)
    if not bank_keys:
        topic_haystack = (topic or "").lower()
        for keywords, keys in SUBJECT_BANK_KEYS:
            if any(k in topic_haystack for k in keywords):
                bank_keys.extend(keys)
                break
    if not bank_keys:
        for bank_key in DOMAIN_QUESTION_BANK:
            if bank_key in haystack or bank_key in (topic or "").lower():
                bank_keys.append(bank_key)
    unique_keys: List[str] = []
    for key in bank_keys:
        if key in DOMAIN_QUESTION_BANK and key not in unique_keys:
            unique_keys.append(key)
    return label, unique_keys


def _shuffle_options(q: Dict[str, str]) -> Dict[str, str]:
    """Regenerate option order and the correct answer letter on every call."""
    labels = ["A", "B", "C", "D"]
    options = [q.get(f"option_{label.lower()}", "") for label in labels]
    correct_label = q.get("correct_option", "A")
    if correct_label not in labels:
        correct_label = "A"
    correct_value = options[labels.index(correct_label)]
    order = [0, 1, 2, 3]
    random.shuffle(order)
    shuffled = [options[i] for i in order]
    new_q = dict(q)
    for label, value in zip(labels, shuffled):
        new_q[f"option_{label.lower()}"] = value
    new_q["correct_option"] = labels[shuffled.index(correct_value)] if correct_value in shuffled else "A"
    return new_q


def _build_builtin_questions(
    clean_topic: str,
    clean_diff: str,
    needed: int,
    subject_label: str,
    bank_keys: List[str],
    material_text: str,
    blocked_norms: set,
) -> List[Dict[str, str]]:
    """Generative built-in agent: builds fresh, non-repeating questions for one subject."""
    results: List[Dict[str, str]] = []
    chosen = set(blocked_norms)
    base_questions: List[Dict[str, str]] = []

    if material_text and len(material_text.strip()) >= 40:
        base_questions.extend(
            _extract_material_questions(material_text, subject_label or clean_topic, clean_diff, max(needed * 2, 4))
        )
    for key in bank_keys:
        base_questions.extend(DOMAIN_QUESTION_BANK.get(key, []))

    exact = [q for q in base_questions if q.get("difficulty") == clean_diff]
    others = [q for q in base_questions if q.get("difficulty") != clean_diff]
    random.shuffle(exact)
    random.shuffle(others)
    ordered = exact + others
    scope = subject_label or clean_topic

    for template in QUESTION_STEM_VARIANTS:
        for q in ordered:
            if len(results) >= needed:
                return results
            text = template.format(subject=scope, question=q["question_text"])
            norm = normalize_question_text(text)
            if norm in chosen:
                continue
            variant = dict(q)
            variant["question_text"] = text
            variant = _shuffle_options(variant)
            chosen.add(norm)
            results.append(variant)

    if len(results) < needed:
        generic = _build_generic_topic_questions(scope, clean_diff, max(needed * 2, 5))
        for template in QUESTION_STEM_VARIANTS:
            for q in generic:
                if len(results) >= needed:
                    return results
                text = template.format(subject=scope, question=q["question_text"])
                norm = normalize_question_text(text)
                if norm in chosen:
                    continue
                variant = dict(q)
                variant["question_text"] = text
                variant = _shuffle_options(variant)
                chosen.add(norm)
                results.append(variant)

    return results


async def _generate_with_gemini(
    topic: str,
    difficulty: str,
    count: int,
    material_text: str,
    course_title: str,
    subject: str = "",
    existing_questions: Optional[List[str]] = None,
) -> Optional[List[Dict[str, str]]]:
    """Call Google Gemini API if GEMINI_API_KEY is configured."""
    if not settings.GEMINI_API_KEY:
        return None

    context_block = f"\nLearning Material Context:\n{material_text[:6000]}\n" if material_text else ""
    avoid_block = ""
    if existing_questions:
        avoid_block = (
            "\nQuestions that already exist. NEVER repeat or closely copy them:\n"
            + "\n".join(f"- {q}" for q in existing_questions[:80])
            + "\n"
        )
    prompt = (
        f"You are an expert university instructor creating multiple-choice assessment questions.\n"
        f"Selected subject (use ONLY this subject): {subject or course_title}\n"
        f"Course: {course_title}\n"
        f"Topic area within the subject: {topic}\n"
        f"Difficulty: {difficulty}\n"
        f"Number of questions: {count}\n"
        f"{context_block}{avoid_block}\n"
        f"Every question and every set of options must be completely new and different from the existing list above.\n"
        f"Return ONLY a valid JSON array (no markdown fences) where each item has exactly these keys:\n"
        f'{{"question_text": "...", "option_a": "...", "option_b": "...", "option_c": "...", '
        f'"option_d": "...", "correct_option": "A"|"B"|"C"|"D", "explanation": "...", "difficulty": "{difficulty}"}}\n'
        f"Ensure questions are unambiguous, academically rigorous, technically accurate, and have one clear correct answer."
    )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.95, "responseMimeType": "application/json"},
    }

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            # Strip accidental markdown code fences
            raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.IGNORECASE).strip()
            parsed = json.loads(raw_text)
            if not isinstance(parsed, list):
                return None

            valid: List[Dict[str, str]] = []
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                correct = str(item.get("correct_option", "")).upper().strip()
                if correct not in {"A", "B", "C", "D"}:
                    continue
                req_keys = ("question_text", "option_a", "option_b", "option_c", "option_d")
                if not all(str(item.get(k, "")).strip() for k in req_keys):
                    continue
                valid.append({
                    "difficulty": item.get("difficulty", difficulty) if item.get("difficulty") in {"easy", "medium", "hard"} else difficulty,
                    "question_text": str(item["question_text"]).strip(),
                    "option_a": str(item["option_a"]).strip()[:500],
                    "option_b": str(item["option_b"]).strip()[:500],
                    "option_c": str(item["option_c"]).strip()[:500],
                    "option_d": str(item["option_d"]).strip()[:500],
                    "correct_option": correct,
                    "explanation": str(item.get("explanation", "")).strip(),
                })
            return valid[:count] if valid else None
    except Exception:
        return None


async def generate_mcq_questions(
    topic: str,
    difficulty: str,
    count: int,
    course_title: str = "",
    material_text: str = "",
    existing_questions: Optional[List[str]] = None,
) -> Tuple[List[Dict[str, str]], str]:
    """Generate MCQ drafts. Returns (questions_list, source_label)."""
    clean_topic = (topic or "Core Concepts").strip()
    clean_diff = difficulty if difficulty in {"easy", "medium", "hard"} else "medium"
    target_count = max(1, min(15, count))
    existing_norm = {
        normalize_question_text(t)
        for t in (existing_questions or [])
        if isinstance(t, str) and t.strip()
    }
    subject_label, bank_keys = _resolve_subject(course_title, "", clean_topic)
    scope = course_title.strip() or subject_label

    # 1. Generative AI agent with Gemini when a key is configured
    gemini_results = await _generate_with_gemini(
        topic=clean_topic,
        difficulty=clean_diff,
        count=target_count,
        material_text=material_text,
        course_title=course_title,
        subject=scope,
        existing_questions=sorted(existing_norm),
    )

    results: List[Dict[str, str]] = []
    chosen = set(existing_norm)
    if gemini_results:
        for q in gemini_results:
            if len(results) >= target_count:
                break
            norm = normalize_question_text(q["question_text"])
            if norm in chosen:
                continue
            chosen.add(norm)
            results.append(_shuffle_options(q))

    # 2. Built-in generative agent (zero API key required), subject-scoped and non-repeating
    if len(results) < target_count:
        results.extend(
            _build_builtin_questions(
                clean_topic=clean_topic,
                clean_diff=clean_diff,
                needed=target_count - len(results),
                subject_label=scope,
                bank_keys=bank_keys,
                material_text=material_text,
                blocked_norms=chosen,
            )
        )

    if gemini_results:
        source_label = f"ScholarPulse Generative AI Agent (Gemini {settings.GEMINI_MODEL})"
    else:
        source_label = "ScholarPulse Generative AI Agent (Built-in)"
    return results[:target_count], source_label


def _builtin_attempt_evaluation(
    assessment_title: str,
    course_title: str,
    student_name: str,
    percentage: float,
    passed: bool,
    passing_percentage: float,
    topic_breakdown: List[dict],
    question_review: List[dict],
) -> Dict[str, Any]:
    total = len(question_review)
    correct = sum(1 for q in question_review if q.get("is_correct"))
    strengths: List[str] = []
    focus_areas: List[str] = []
    study_plan: List[str] = []

    for t in topic_breakdown:
        pct = float(t.get("percentage", 0.0))
        if pct >= 70:
            strengths.append(f"{t['topic']}: strong result at {pct}% ({t.get('correct_count', 0)}/{t.get('total_count', 0)} correct).")
        elif pct < 50:
            focus_areas.append(f"{t['topic']}: scored {pct}%, below the 50% pass line. Revise this topic first.")
        else:
            focus_areas.append(f"{t['topic']}: scored {pct}%. More practice will raise this result.")

    if not strengths:
        strengths.append(
            f"You completed the assessment and answered {correct} of {total} questions correctly. "
            "Your effort gives a clear base for the next study step."
        )
    if not focus_areas and percentage < 100.0:
        focus_areas.append("Review the questions you missed to reach full marks.")
    if not focus_areas and percentage >= 100.0:
        focus_areas.append("No weak areas in this assessment. Keep the knowledge fresh with regular practice.")

    for t in topic_breakdown:
        if float(t.get("percentage", 0.0)) < 50:
            study_plan.append(
                f"Re-read the {course_title} materials for {t['topic']} and write a short summary. "
                "Then solve 5 practice questions on this topic."
            )
    study_plan.append("Review the explanation for every incorrect answer below and note the correct concept.")
    study_plan.append("Retake a fresh practice set on the same subject after one review session.")
    if len(study_plan) > 4:
        study_plan = study_plan[:4]

    if passed:
        summary = (
            f"{student_name} passed {assessment_title} in {course_title} with {percentage}% "
            f"({correct}/{total} correct), above the {passing_percentage}% pass mark."
        )
    else:
        summary = (
            f"{student_name} scored {percentage}% on {assessment_title} in {course_title} "
            f"({correct}/{total} correct), below the {passing_percentage}% pass mark. "
            "Use the plan below to close the weak topics."
        )

    feedback: List[dict] = []
    for q in question_review:
        explanation = q.get("explanation") or ""
        if q.get("is_correct"):
            text = f"Correct. {explanation}".strip()
        elif not q.get("selected_option"):
            text = (
                f"No answer selected. The correct answer is {q.get('correct_option')}. {explanation}"
            ).strip()
        else:
            correct_text = q.get(f"option_{str(q.get('correct_option', 'A')).lower()}", "")
            text = (
                f"You chose {q.get('selected_option')}. The correct answer is {q.get('correct_option')} "
                f"({correct_text}). {explanation}"
            ).strip()
        feedback.append({
            "question_id": q.get("question_id"),
            "topic": q.get("topic"),
            "is_correct": bool(q.get("is_correct")),
            "feedback": text,
        })

    return {
        "summary": summary,
        "strengths": strengths,
        "focus_areas": focus_areas,
        "study_plan": study_plan,
        "question_feedback": feedback,
        "ai_source": "ScholarPulse Generative AI Agent (Built-in)",
    }


def _evaluate_with_gemini(
    assessment_title: str,
    course_title: str,
    student_name: str,
    percentage: float,
    passed: bool,
    passing_percentage: float,
    topic_breakdown: List[dict],
    question_review: List[dict],
) -> Optional[Dict[str, Any]]:
    if not settings.GEMINI_API_KEY:
        return None
    data = {
        "assessment": assessment_title,
        "subject": course_title,
        "student": student_name,
        "percentage": percentage,
        "passed": passed,
        "passing_percentage": passing_percentage,
        "topics": [
            {"topic": t.get("topic"), "percentage": t.get("percentage"), "correct": t.get("correct_count"), "total": t.get("total_count")}
            for t in topic_breakdown
        ],
        "questions": [
            {
                "question_id": q.get("question_id"),
                "topic": q.get("topic"),
                "question_text": q.get("question_text"),
                "selected_option": q.get("selected_option"),
                "correct_option": q.get("correct_option"),
                "is_correct": q.get("is_correct"),
            }
            for q in question_review
        ],
    }
    prompt = (
        "You are an academic assessment evaluation agent. Evaluate this student result.\n"
        f"Data: {json.dumps(data)}\n"
        "Return ONLY a valid JSON object with keys: summary (string), strengths (array of strings), "
        "focus_areas (array of strings), study_plan (array of strings), "
        "question_feedback (array of {question_id, feedback}).\n"
        "Be specific, encouraging, and accurate. Use the selected subject only."
    )
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    try:
        resp = httpx.post(
            url,
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.5, "responseMimeType": "application/json"},
            },
            timeout=25.0,
        )
        if resp.status_code != 200:
            return None
        raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()
        parsed = json.loads(raw)
        if not isinstance(parsed, dict) or not parsed.get("summary"):
            return None
        return {
            "summary": str(parsed.get("summary", "")).strip(),
            "strengths": [str(x) for x in parsed.get("strengths", []) if str(x).strip()][:8],
            "focus_areas": [str(x) for x in parsed.get("focus_areas", []) if str(x).strip()][:8],
            "study_plan": [str(x) for x in parsed.get("study_plan", []) if str(x).strip()][:8],
            "question_feedback": [
                {
                    "question_id": item.get("question_id"),
                    "topic": None,
                    "is_correct": None,
                    "feedback": str(item.get("feedback", "")).strip(),
                }
                for item in parsed.get("question_feedback", [])
                if isinstance(item, dict) and str(item.get("feedback", "")).strip()
            ],
            "ai_source": f"ScholarPulse Generative AI Agent (Gemini {settings.GEMINI_MODEL})",
        }
    except Exception:
        return None


def evaluate_attempt(
    assessment_title: str,
    course_title: str,
    student_name: str,
    percentage: float,
    passed: bool,
    passing_percentage: float,
    topic_breakdown: List[dict],
    question_review: List[dict],
) -> Dict[str, Any]:
    """Generative AI evaluation agent for a graded attempt. Works with or without an API key."""
    gemini = _evaluate_with_gemini(
        assessment_title, course_title, student_name, percentage, passed,
        passing_percentage, topic_breakdown, question_review,
    )
    if gemini:
        return gemini
    return _builtin_attempt_evaluation(
        assessment_title, course_title, student_name, percentage, passed,
        passing_percentage, topic_breakdown, question_review,
    )
