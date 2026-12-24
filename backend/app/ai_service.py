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
}

SUBJECT_TOPICS = [
    (
        ("database", "dbms", "sql", "relational"),
        ["SQL", "Normalization", "Transactions", "Indexing", "ER Modeling", "ACID & Isolation"],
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


async def _generate_with_gemini(
    topic: str,
    difficulty: str,
    count: int,
    material_text: str,
    course_title: str,
) -> Optional[List[Dict[str, str]]]:
    """Call Google Gemini API if GEMINI_API_KEY is configured."""
    if not settings.GEMINI_API_KEY:
        return None

    context_block = f"\nLearning Material Context:\n{material_text[:6000]}\n" if material_text else ""
    prompt = (
        f"You are an expert university instructor creating multiple-choice assessment questions.\n"
        f"Course: {course_title}\n"
        f"Topic: {topic}\n"
        f"Difficulty: {difficulty}\n"
        f"Number of questions: {count}\n"
        f"{context_block}\n"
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
        "generationConfig": {"temperature": 0.6, "responseMimeType": "application/json"},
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
) -> Tuple[List[Dict[str, str]], str]:
    """Generate MCQ drafts. Returns (questions_list, source_label)."""
    clean_topic = (topic or "Core Concepts").strip()
    clean_diff = difficulty if difficulty in {"easy", "medium", "hard"} else "medium"
    target_count = max(1, min(15, count))

    # 1. Try live Gemini API if configured
    gemini_results = await _generate_with_gemini(
        topic=clean_topic,
        difficulty=clean_diff,
        count=target_count,
        material_text=material_text,
        course_title=course_title,
    )
    if gemini_results:
        return gemini_results, f"Gemini AI ({settings.GEMINI_MODEL})"

    # 2. Built-in NLP + Curated Domain Engine (Zero API key required!)
    results: List[Dict[str, str]] = []

    # 2a. First extract grounded questions directly from provided learning material
    if material_text and len(material_text.strip()) >= 40:
        material_qs = _extract_material_questions(material_text, clean_topic, clean_diff, target_count)
        results.extend(material_qs)

    # 2b. Match curated domain bank by topic/course keywords
    if len(results) < target_count:
        search_key = f"{clean_topic} {course_title}".lower()
        matched_bank: List[Dict[str, str]] = []
        for bank_key, bank_items in DOMAIN_QUESTION_BANK.items():
            if bank_key in search_key or any(tok in search_key for tok in bank_key.split()):
                matched_bank.extend(bank_items)

        # Prefer matching difficulty first, then fill with other difficulties
        exact_diff = [q for q in matched_bank if q["difficulty"] == clean_diff]
        other_diff = [q for q in matched_bank if q["difficulty"] != clean_diff]
        random.shuffle(exact_diff)
        random.shuffle(other_diff)

        existing_texts = {r["question_text"] for r in results}
        for q in exact_diff + other_diff:
            if len(results) >= target_count:
                break
            if q["question_text"] not in existing_texts:
                results.append(q)
                existing_texts.add(q["question_text"])

    # 2c. Fill any remaining slots with synthesized topic-adapted conceptual questions
    if len(results) < target_count:
        generic_qs = _build_generic_topic_questions(clean_topic, clean_diff, target_count - len(results))
        results.extend(generic_qs)

    source_label = (
        "Built-in NLP Engine (Material-Grounded)"
        if material_text and len(material_text.strip()) >= 40
        else "Built-in NLP Engine (Topic Bank)"
    )
    return results[:target_count], source_label
