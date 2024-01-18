"""Configuration for the GitHub repository catalog pipeline.

The catalog is a single nested tree: repositories are attached to
``<category-path>/repositories`` leaves.  This module owns the topic
definitions, the category rules, and the spam filter.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = Path(os.environ.get("ATLAS_GITHUB_CACHE", Path.home() / ".cache" / "atlas-github"))
DATA_DIR = ROOT / "docs" / "github" / "data"

STAR_USER = os.environ.get("ATLAS_GITHUB_USER", "amirphl")
WINDOW_YEARS = 5
TRENDING_LANGUAGES = ("python", "go", "rust", "cpp")
TRENDING_SOURCE = "larsbijl/trending_archive"
TRENDING_FALLBACK_SOURCE = "antonkomarev/github-trending-archive"

# Trending topic -> tree path.  The topic name is also stored as evidence.
TRENDING_TOPICS: dict[str, str] = {
    "rust": "languages/rust",
    "go": "languages/golang",
    "python": "languages/python",
    "cpp": "languages/cpp",
    "ai": "ai/github-todo-organize",
    "llm": "ai/github-todo-organize/llm",
    "blockchain": "blockchain/github",
    "quant-finance": "finance/quant-finance",
    "option-pricing": "finance/option-pricing",
    "algorithmic-trading": "finance/algorithmic-trading",
    "system-design": "software-architecture/github",
}

# Raw GitHub topics that feed each trending topic.
TOPIC_TAGS: dict[str, tuple[str, ...]] = {
    "rust": (),
    "go": (),
    "python": (),
    "cpp": (),
    "ai": (
        "ai",
        "artificial-intelligence",
        "machine-learning",
        "deep-learning",
        "ml",
        "data-science",
        "neural-network",
        "pytorch",
        "tensorflow",
        "generative-ai",
        "genai",
    ),
    "llm": (
        "llm",
        "large-language-model",
        "language-model",
        "gpt",
        "chatgpt",
        "llama",
        "llm-inference",
        "llm-serving",
        "rag",
        "prompt-engineering",
        "transformers",
        "openai",
        "embeddings",
        "vector-database",
        "agents",
        "ai-agents",
        "deepseek",
        "qwen",
        "mistral",
        "gemma",
        "phi",
        "kimi",
        "grok",
    ),
    "blockchain": (
        "blockchain",
        "ethereum",
        "solana",
        "web3",
        "defi",
        "bitcoin",
        "smart-contracts",
        "cryptocurrency",
        "solidity",
        "nft",
        "evm",
    ),
    "quant-finance": (
        "quantitative-finance",
        "quant",
        "quantitative-trading",
        "quant-trading",
        "portfolio-optimization",
        "risk-management",
        "financial-engineering",
        "finance",
        "financial-analysis",
        "market-data",
        "capital-markets",
    ),
    "option-pricing": (
        "option-pricing",
        "options",
        "options-trading",
        "derivatives",
        "black-scholes",
        "implied-volatility",
        "volatility",
        "greeks",
    ),
    "algorithmic-trading": (
        "algorithmic-trading",
        "algotrading",
        "trading",
        "trading-bot",
        "backtesting",
        "hft",
        "market-making",
        "arbitrage",
        "trading-strategies",
        "trading-algorithms",
    ),
    "system-design": (
        "system-design",
        "distributed-systems",
        "scalability",
        "microservices",
        "architecture",
        "high-availability",
        "event-driven",
    ),
}

# Entries surfaced in the master index.  Order defines display order.
TARGETS: dict[str, str] = {
    "ai/github-todo-organize": "AI & Machine Learning",
    "ai/agentic-coding": "Agentic Coding",
    "ai/github-todo-organize/llm": "Large Language Models",
    "ai/github-todo-organize/vision": "Computer Vision",
    "ai/github-todo-organize/nlp": "Natural Language Processing",
    "ai/github-todo-organize/transformers": "Transformers",
    "ai/github-todo-organize/reinforcement-learning": "Reinforcement Learning",
    "ai/github-todo-organize/multimodal": "Multimodal",
    "ai/github-todo-organize/speech": "Speech & Audio",
    "ai/github-todo-organize/time-series": "Time Series",
    "ai/github-todo-organize/gan": "Generative Adversarial Networks",
    "ai/github-todo-organize/recommendation-systems": "Recommendation Systems",
    "ai/github-todo-organize/code-assistant": "Code Assistants",
    "ai/tools": "AI Tooling",
    "ai/kaggle": "Kaggle & Competitions",
    "ai/books": "AI Books",
    "ai/courses": "AI Courses",
    "finance/quant-finance": "Quantitative Finance",
    "finance/option-pricing": "Option Pricing & Derivatives",
    "finance/algorithmic-trading": "Algorithmic Trading",
    "blockchain/github": "Blockchain & Crypto",
    "blockchain/github/finance-and-algo-trading": "Blockchain Finance & Trading",
    "blockchain/dev": "Blockchain Development",
    "blockchain/exchange/open-source-projects": "Crypto Exchanges",
    "blockchain/metaverse": "Metaverse",
    "blockchain/papers": "Blockchain Papers",
    "data/kafka": "Kafka Event Streaming",
    "data/spark": "Apache Spark",
    "data/flink": "Apache Flink",
    "data/postgres": "PostgreSQL",
    "data/redis": "Redis",
    "data/clickhouse": "ClickHouse",
    "data/tidb": "TiDB",
    "data/mongodb": "MongoDB",
    "data/arrow": "Arrow & DataFusion",
    "data/supabase": "Supabase",
    "data/questdb": "QuestDB",
    "data/scylladb": "ScyllaDB",
    "data/cockroachdb": "CockroachDB",
    "data/nebula": "NebulaGraph",
    "data/elastic-search": "Elasticsearch",
    "data/typesense": "Typesense",
    "data/misc": "Data Infrastructure (Other)",
    "languages/rust": "Rust",
    "languages/golang": "Go",
    "languages/python": "Python",
    "languages/cpp": "C++",
    "languages/c": "C",
    "languages/javascript": "JavaScript",
    "languages/typescript": "TypeScript",
    "languages/java-scala": "Java & Scala",
    "languages/kotlin": "Kotlin",
    "languages/erlang-elixir": "Erlang & Elixir",
    "languages/csharp": "C# & .NET",
    "languages/php": "PHP",
    "languages/swift": "Swift",
    "languages/ruby": "Ruby",
    "languages/dart": "Dart",
    "languages/other": "Other Languages",
    "learning-library/computer-science": "Computer Science Curricula",
    "software-architecture/github": "System Design & Architecture",
    "software-architecture/machine-learning-system-design": "ML System Design",
    "software-architecture/concepts": "Architecture Concepts",
    "security/github": "Security",
    "security/courses": "Security Courses",
    "security/misc": "Security (Other)",
    "web-and-runtime/react": "React",
    "web-and-runtime/django": "Django",
    "web-and-runtime/front-end": "Front-End",
    "web-and-runtime/http": "HTTP & Protocols",
    "web-and-runtime/wasm": "WebAssembly",
    "engineering-practice/devops": "DevOps & Infrastructure",
    "engineering-practice/cloud": "Cloud",
    "engineering-practice/linux": "Linux",
    "engineering-practice/testing": "Testing",
    "engineering-practice/serialization": "Serialization",
    "engineering-practice/regex": "Regular Expressions",
    "engineering-practice/vim": "Vim & Neovim",
    "engineering-practice/agile": "Agile",
    "engineering-practice/software-engineering-productivity": "Software Engineering Productivity",
    "productivity": "Productivity",
    "algorithms-and-competitive-programming/github": "Algorithms & Competitive Programming",
    "algorithms-and-competitive-programming/resources": "Algorithms Resources",
    "algorithms-and-competitive-programming/websites": "Algorithms Websites",
    "learning-library/books": "Books",
    "learning-library/tech-blogs": "Tech Blogs",
    "github-collections/awesome": "Awesome Lists",
    "github-collections/tutorials": "Tutorials",
    "github-collections/best-practices": "Best Practices",
    "github-collections/cheatsheets": "Cheatsheets",
    "github-collections/checklists": "Checklists",
    "career/interview": "Interview Preparation",
    "career/linkedin": "LinkedIn & Career",
    "business/startup": "Startups",
    "business/marketing": "Marketing",
    "people/famous-cs-scientists-and-engineers": "Famous CS Scientists & Engineers",
    "research": "Research",
    "github-collections/repositories": "Uncategorized",
}

FALLBACK_PATH = "github-collections/repositories"

LANG_PATHS: dict[str, str] = {
    "rust": "languages/rust",
    "go": "languages/golang",
    "python": "languages/python",
    "c++": "languages/cpp",
    "c": "languages/c",
    "javascript": "languages/javascript",
    "typescript": "languages/typescript",
    "java": "languages/java-scala",
    "scala": "languages/java-scala",
    "kotlin": "languages/kotlin",
    "elixir": "languages/erlang-elixir",
    "erlang": "languages/erlang-elixir",
    "c#": "languages/csharp",
    "f#": "languages/csharp",
    "php": "languages/php",
    "swift": "languages/swift",
    "ruby": "languages/ruby",
    "dart": "languages/dart",
    "jupyter notebook": "ai/github-todo-organize",
    "html": "web-and-runtime/front-end",
    "css": "web-and-runtime/front-end",
    "scss": "web-and-runtime/front-end",
    "vue": "web-and-runtime/front-end",
    "svelte": "web-and-runtime/front-end",
    "shell": "engineering-practice/linux",
    "bash": "engineering-practice/linux",
    "powershell": "engineering-practice/linux",
    "batchfile": "engineering-practice/linux",
    "solidity": "blockchain/dev",
    "lua": "languages/other",
    "r": "languages/other",
    "julia": "languages/other",
    "haskell": "languages/other",
    "ocaml": "languages/other",
    "clojure": "languages/other",
    "zig": "languages/other",
    "nim": "languages/other",
    "perl": "languages/other",
    "groovy": "languages/other",
}


@dataclass(frozen=True)
class Category:
    path: str
    topics: frozenset[str] = field(default_factory=frozenset)
    keywords: tuple[re.Pattern[str], ...] = ()
    languages: frozenset[str] = field(default_factory=frozenset)


def _rx(*patterns: str) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p, re.IGNORECASE) for p in patterns)


CATEGORIES: tuple[Category, ...] = (
    Category(
        "finance/option-pricing",
        frozenset(TOPIC_TAGS["option-pricing"]),
        _rx(r"option pricing", r"black[- ]scholes", r"implied volatilit", r"\bgreeks\b", r"monte[- ]carlo pric", r"\bderivatives?\b"),
    ),
    Category(
        "finance/algorithmic-trading",
        frozenset(TOPIC_TAGS["algorithmic-trading"]),
        _rx(r"trading bot", r"copy trading", r"polymarket", r"backtest", r"order book", r"market mak", r"exchange api", r"\bstrategy\b", r"\balpha\b", r"limit order"),
    ),
    Category(
        "finance/quant-finance",
        frozenset(TOPIC_TAGS["quant-finance"]),
        _rx(r"\bquant\b", r"portfolio", r"risk model", r"factor model", r"market data", r"financial", r"\bfinance\b"),
    ),
    Category(
        "blockchain/github",
        frozenset(TOPIC_TAGS["blockchain"]),
        _rx(r"blockchain", r"ethereum", r"solidity", r"web3", r"\bdefi\b", r"\bnft\b", r"wallet", r"smart contract", r"\bevm\b", r"bitcoin"),
    ),
    Category(
        "ai/github-todo-organize/llm",
        frozenset(TOPIC_TAGS["llm"]),
        _rx(r"\bllms?\b", r"large language model", r"\bgpt\b", r"\bllama\b", r"inference engine", r"\brag\b", r"embedding", r"prompt", r"chatbot", r"language model", r"deepseek", r"\bqwen\b", r"mistral", r"\bgemini\b", r"\bclaude\b", r"mixture of experts"),
    ),
    Category(
        "ai/github-todo-organize/vision",
        frozenset({"computer-vision", "image-processing", "diffusion", "stable-diffusion", "object-detection", "segmentation", "image-generation", "video-generation", "yolo"}),
        _rx(r"computer vision", r"image", r"diffusion", r"object detection", r"segmentation", r"\byolo\b", r"video generat", r"stable diffusion"),
    ),
    Category(
        "ai/github-todo-organize/nlp",
        frozenset({"nlp", "natural-language-processing", "text-classification", "ner", "sentiment-analysis", "tokenization"}),
        _rx(r"\bnlp\b", r"natural language", r"tokeniz", r"sentiment", r"named entity", r"text classification"),
    ),
    Category(
        "ai/github-todo-organize/transformers",
        frozenset({"transformers", "attention", "bert", "fine-tuning"}),
        _rx(r"transformer", r"\bbert\b", r"attention mechanism", r"fine[- ]tun"),
    ),
    Category(
        "ai/github-todo-organize/reinforcement-learning",
        frozenset({"reinforcement-learning", "rl", "gym", "openai-gym", "multi-agent"}),
        _rx(r"reinforcement learning", r"\brl\b", r"gym", r"multi[- ]agent", r"policy gradient"),
    ),
    Category(
        "ai/github-todo-organize/speech",
        frozenset({"speech", "speech-recognition", "tts", "text-to-speech", "asr", "audio", "whisper"}),
        _rx(r"\bspeech\b", r"text[- ]to[- ]speech", r"\btts\b", r"\basr\b", r"whisper", r"audio"),
    ),
    Category(
        "ai/github-todo-organize/multimodal",
        frozenset({"multimodal", "vision-language", "vlm", "text-to-image", "text-to-video"}),
        _rx(r"multimodal", r"vision[- ]language", r"\bvlm\b", r"text[- ]to[- ]image", r"text[- ]to[- ]video"),
    ),
    Category(
        "ai/github-todo-organize/time-series",
        frozenset({"time-series", "forecasting", "time-series-analysis", "anomaly-detection"}),
        _rx(r"time series", r"forecast", r"anomaly detection"),
    ),
    Category(
        "ai/github-todo-organize/gan",
        frozenset({"gan", "generative-adversarial-network"}),
        _rx(r"\bgans?\b", r"generative adversarial"),
    ),
    Category(
        "ai/github-todo-organize/recommendation-systems",
        frozenset({"recommendation-system", "recommender-system", "recsys", "collaborative-filtering"}),
        _rx(r"recommend", r"collaborative filtering", r"recsys"),
    ),
    Category(
        "ai/github-todo-organize/code-assistant",
        frozenset({"copilot", "code-generation", "coding-agent", "code-assistant", "developer-tools", "ide"}),
        _rx(r"copilot", r"code generation", r"coding agent", r"code assistant", r"programming assistant", r"\bide\b"),
    ),
    Category(
        "ai/github-todo-organize",
        frozenset(TOPIC_TAGS["ai"]),
        _rx(r"\bai\b", r"machine learning", r"deep learning", r"neural network", r"\bmlops?\b", r"inference", r"\bmodel\b", r"training"),
    ),
    Category(
        "ai/tools",
        frozenset({"ai-tools", "llm-tools", "prompt", "agents"}),
        _rx(r"ai tool", r"toolkit for ai", r"prompt tool"),
    ),
    Category(
        "data/kafka",
        frozenset({"kafka", "event-streaming"}),
        _rx(r"\bkafka\b", r"event streaming", r"event[- ]driven"),
    ),
    Category("data/spark", frozenset({"spark", "pyspark"}), _rx(r"apache spark", r"\bspark\b")),
    Category("data/flink", frozenset({"flink", "stream-processing"}), _rx(r"apache flink", r"\bflink\b")),
    Category("data/postgres", frozenset({"postgresql", "postgres", "sql"}), _rx(r"postgres", r"\bsql\b")),
    Category("data/redis", frozenset({"redis", "key-value-store", "cache"}), _rx(r"\bredis\b", r"key[- ]value store", r"in-memory cache")),
    Category("data/clickhouse", frozenset({"clickhouse", "olap"}), _rx(r"clickhouse", r"\bolap\b", r"columnar")),
    Category("data/tidb", frozenset({"tidb"}), _rx(r"\btidb\b")),
    Category("data/mongodb", frozenset({"mongodb", "document-database"}), _rx(r"mongo", r"document database")),
    Category("data/arrow", frozenset({"apache-arrow", "datafusion", "parquet"}), _rx(r"arrow", r"datafusion", r"parquet")),
    Category("data/supabase", frozenset({"supabase"}), _rx(r"supabase")),
    Category("data/questdb", frozenset({"questdb", "time-series-database"}), _rx(r"questdb", r"time[- ]series database")),
    Category("data/scylladb", frozenset({"scylladb", "cassandra"}), _rx(r"scylla", r"cassandra")),
    Category("data/cockroachdb", frozenset({"cockroachdb"}), _rx(r"cockroach")),
    Category("data/nebula", frozenset({"graph-database", "neo4j"}), _rx(r"graph database", r"\bneo4j\b", r"\bnebula\b")),
    Category("data/elastic-search", frozenset({"elasticsearch", "search-engine", "lucene"}), _rx(r"elasticsearch", r"search engine", r"\blucene\b")),
    Category("data/typesense", frozenset({"typesense", "full-text-search"}), _rx(r"typesense", r"full[- ]text search")),
    Category("data/misc", frozenset({"database", "distributed-database", "storage-engine", "sql", "streaming", "queue", "data-engineering", "dataset", "datasets", "open-data"}), _rx(r"database", r"storage engine", r"message queue", r"\betl\b", r"data pipeline", r"\bdatasets?\b")),
    Category(
        "software-architecture/github",
        frozenset(TOPIC_TAGS["system-design"]),
        _rx(r"system design", r"distributed system", r"scalab", r"microservice", r"architecture", r"design pattern", r"\bddd\b", r"event sourcing", r"\bcqrs\b"),
    ),
    Category(
        "software-architecture/machine-learning-system-design",
        frozenset({"ml-system-design", "mlops", "model-serving", "feature-store"}),
        _rx(r"ml system", r"model serving", r"feature store", r"mlops"),
    ),
    Category(
        "security/github",
        frozenset({"security", "cybersecurity", "penetration-testing", "vulnerability", "malware", "cryptography", "encryption", "reverse-engineering", "ctf", "exploit"}),
        _rx(r"security", r"penetration test", r"vulnerabilit", r"malware", r"cryptograph", r"encryption", r"reverse engineering", r"\bctf\b", r"exploit"),
    ),
    Category(
        "web-and-runtime/react",
        frozenset({"react", "reactjs", "nextjs"}),
        _rx(r"\breact\b", r"next\.js"),
    ),
    Category("web-and-runtime/django", frozenset({"django"}), _rx(r"django")),
    Category(
        "web-and-runtime/front-end",
        frozenset({"frontend", "vue", "svelte", "css", "html", "ui", "web-components"}),
        _rx(r"front[- ]end", r"\bvue\b", r"svelte", r"\bcss\b", r"\bhtml\b", r"ui component"),
    ),
    Category("web-and-runtime/wasm", frozenset({"webassembly", "wasm", "wasmtime"}), _rx(r"webassembly", r"\bwasm\b")),
    Category("web-and-runtime/http", frozenset({"http", "grpc", "proxy", "networking", "protocol"}), _rx(r"\bhttp\b", r"\bgrpc\b", r"\bproxy\b", r"\bprotocol\b")),
    Category(
        "engineering-practice/devops",
        frozenset({"devops", "kubernetes", "docker", "terraform", "ci-cd", "ansible", "observability", "prometheus", "grafana", "infrastructure", "container"}),
        _rx(r"devops", r"kubernetes", r"docker", r"terraform", r"ci/cd", r"ansible", r"observability", r"prometheus", r"grafana", r"infrastructure as code"),
    ),
    Category("engineering-practice/cloud", frozenset({"aws", "gcp", "azure", "cloud", "serverless"}), _rx(r"\baws\b", r"\bgcp\b", r"azure", r"cloud native", r"serverless")),
    Category("engineering-practice/linux", frozenset({"linux", "kernel", "bash", "shell", "unix", "operating-system"}), _rx(r"\blinux\b", r"kernel", r"bash", r"shell script", r"\bunix\b")),
    Category("engineering-practice/testing", frozenset({"testing", "pytest", "unittest", "fuzzing", "e2e", "test-automation"}), _rx(r"testing", r"pytest", r"unit test", r"fuzz", r"e2e")),
    Category("engineering-practice/serialization", frozenset({"protobuf", "grpc", "serialization", "json", "yaml", "msgpack", "avro"}), _rx(r"protobuf", r"serializ", r"msgpack", r"\bavro\b", r"data format")),
    Category("engineering-practice/vim", frozenset({"vim", "neovim", "nvim", "vim-plugin"}), _rx(r"\bvim\b", r"neovim", r"\bnvim\b")),
    Category("engineering-practice/regex", frozenset({"regex", "regular-expression"}), _rx(r"regex", r"regular expression")),
    Category("engineering-practice/agile", frozenset({"agile", "scrum", "kanban"}), _rx(r"agile", r"scrum", r"kanban")),
    Category(
        "algorithms-and-competitive-programming/github",
        frozenset({"algorithm", "algorithms", "competitive-programming", "leetcode", "data-structures", "interview", "dynamic-programming", "graph-algorithms"}),
        _rx(r"algorithm", r"competitive programming", r"leetcode", r"data structure", r"dynamic programming", r"graph algorithm"),
    ),
    Category("algorithms-and-competitive-programming/websites", frozenset({"online-judge", "codeforces"}),
             _rx(r"codeforces", r"online judge", r"competitive programming platform")),
    Category("learning-library/books", frozenset({"book", "books", "ebook"}), _rx(r"book", r"ebook", r"textbook", r"book series")),
    Category("learning-library/computer-science", frozenset({"computer-science", "curriculum", "self-taught"}), _rx(r"computer science", r"self[- ]taught", r"curriculum")),
    Category("learning-library/tech-blogs", frozenset({"blog", "engineering-blog", "newsletter"}), _rx(r"blog", r"newsletter")),
    Category("github-collections/awesome", frozenset({"awesome", "awesome-list"}), _rx(r"awesome[- ]list", r"curated list", r"\bawesome[-_.]", r"\bcollection\b", r"\bresources\b")),
    Category("github-collections/tutorials", frozenset({"tutorial", "tutorial-code", "tutorial-exercises", "course", "learning", "education", "workshop", "examples"}), _rx(r"tutorial", r"course", r"learning", r"workshop", r"from scratch", r"build[- ]your[- ]own")),
    Category("github-collections/best-practices", frozenset({"best-practices", "guidelines", "style-guide"}), _rx(r"best practice", r"guideline", r"style guide")),
    Category("github-collections/cheatsheets", frozenset({"cheatsheet", "reference"}), _rx(r"cheat ?sheet", r"quick reference")),
    Category("github-collections/checklists", frozenset({"checklist"}), _rx(r"checklist")),
    Category("career/interview", frozenset({"interview", "interview-questions", "resume", "jobs"}), _rx(r"interview", r"resume", r"\bcv\b", r"hiring")),
    Category("career/linkedin", frozenset({"linkedin"}), _rx(r"linkedin")),
    Category("business/startup", frozenset({"startup", "entrepreneurship", "saas"}), _rx(r"startup", r"entrepreneur", r"\bsaas\b")),
    Category("business/marketing", frozenset({"marketing", "seo", "growth"}), _rx(r"marketing", r"\bseo\b", r"growth hacking")),
    Category("people/famous-cs-scientists-and-engineers", frozenset({"awesome-people"}), _rx(r"famous (computer|cs)", r"notable (engineers|scientists)")),
    Category("research", frozenset({"research", "paper", "papers", "arxiv", "survey"}), _rx(r"\bpaper", r"\barxiv\b", r"survey", r"research")),
    Category("ai/kaggle", frozenset({"kaggle", "competition", "data-science-competition"}), _rx(r"kaggle", r"competition")),
    Category("ai/books", frozenset({"deep-learning-book", "machine-learning-book"}), _rx(r"book about (ai|ml|machine learning|deep learning)")),
    Category("ai/courses", frozenset({"course", "mooc"}), _rx(r"course on (ai|ml|machine learning|deep learning)")),
    Category("blockchain/dev", frozenset({"ethereum-development", "solidity", "smart-contracts", "web3", "dapp"}), _rx(r"smart contract", r"solidity", r"dapp", r"web3")),
    Category("blockchain/exchange/open-source-projects", frozenset({"exchange", "crypto-exchange", "trading-platform"}), _rx(r"exchange", r"trading platform")),
    Category("blockchain/metaverse", frozenset({"metaverse", "vr", "ar", "3d"}), _rx(r"metaverse", r"virtual reality", r"augmented reality")),
    Category("blockchain/papers", frozenset({"paper", "whitepaper"}), _rx(r"whitepaper", r"paper")),
    Category("algorithms-and-competitive-programming/resources", frozenset({"algorithm-resources"}), _rx(r"algorithm (notes|resources)")),
    Category("security/courses", frozenset({"security-course"}), _rx(r"security course")),
    Category("software-architecture/concepts", frozenset({"architecture-concepts"}), _rx(r"architecture concept")),
)

# Spam / low-value repository detection.  Applied to trending sources only:
# anything the user starred is always kept.
SPAM_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"wallet[- ]?stealer",
        r"stealer",
        r"auto[- ]?farmer",
        r"autofarm",
        r"auto[- ]?clicker",
        r"autoclicker",
        r"sniper[- ]?bot",
        r"arbitrage[- ]?bot",
        r"airdrop[- ]?(bot|hunter)",
        r"claim[- ]?bot",
        r"auto[- ]?bot",
        r"cracked",
        r"keygen",
        r"nulled",
        r"(free|full)[- ]version[- ]download",
        r"apk[- ]?mod",
        r"torrent",
        r"spotify (premium|free)",
        r"netflix (account|free)",
        r"hack(ing)? (facebook|instagram|whatsapp|account)",
        r"free (followers|likes|views)",
        r"sub4sub",
        r"onlyfans",
    )
)
SPAM_NAME_PATTERN = re.compile(
    r"(stealer|autofarm|autoclicker|wallet[- ]?drainer|sniper[- ]?bot|free[- ]?premium|mod[- ]?apk|keygen|cracked|torrent)",
    re.IGNORECASE,
)
SPAM_ALLOWLIST: frozenset[str] = frozenset(
    {
        "freqtrade/freqtrade",
        "hummingbot/hummingbot",
        "jesse-ai/jesse",
        "robertmartin8/pyportfolio",
        "nautechsystems/nautilus_trader",
        "ccxt/ccxt",
        "quantconnect/lean",
        "ranaroussi/yfinance",
        "openbb-finance/openbb",
        "gbeced/basana",
        "microsoft/qlib",
        "ai4finance-foundation/finrl",
    }
)

# Classification tuning.
MIN_PRIMARY_SCORE = 6.0
SECONDARY_RATIO = 0.5
MAX_SECONDARY = 2
WEAK_PRIMARY_SCORE = 8.0

# Trending data quality: repos with fewer stars gained on a ranked day than this
# are recorded in the dataset but not shown on tree pages, unless they ranked #1.
TREE_MIN_STARS_GAINED = 25

MAX_ENTRIES_PER_PAGE = 2000
