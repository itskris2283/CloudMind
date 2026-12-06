# CloudMind

**AI Operating System for Cloud Infrastructure**

CloudMind is an AI-powered platform that understands Infrastructure-as-Code the same way an experienced Cloud Architect does. It reads Terraform, Kubernetes, Docker Compose, Helm, and CloudFormation, builds knowledge graphs, analyzes security, generates documentation, and answers natural language questions about your infrastructure.

## Features

- **Infrastructure Parsing** - Parse Terraform, Kubernetes, Docker Compose, Helm, and CloudFormation
- **Knowledge Graph** - Visual interactive graph (ReactFlow) of all resources and their relationships
- **AI Chat** - Natural language conversations about your infrastructure via OpenRouter
- **Security Analysis** - Automatic detection of vulnerabilities, open ports, hardcoded secrets, and misconfigurations
- **Infrastructure DNA** - Comprehensive 14-dimension health scoring (security, scalability, availability, DR, cost, and more)
- **Documentation Generation** - Auto-generated architecture docs (overview, architecture, resources, security, dependencies)
- **Report Generation** - Security reports, DNA/health reports, and infrastructure summaries
- **Semantic Search** - Find resources by meaning using sentence transformers + ChromaDB vector search
- **Auth** - JWT-based registration and login with refresh tokens
- **CloudMind Impact (CLI & CI)** - Offline Git revision diffing, downstream blast radius analysis, and security regression detection for Terraform pull requests (see [docs/CLOUDMIND_IMPACT.md](docs/CLOUDMIND_IMPACT.md))

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 18, TypeScript, TailwindCSS, Vite, ReactFlow, TanStack Query |
| Backend | Python 3.10+, FastAPI, Motor (async MongoDB driver) |
| AI | OpenRouter (free tier: `openrouter/free` routes to Gemini, Llama, etc.), Sentence Transformers, ChromaDB |
| Graph | NetworkX (community detection, centrality, SPOF analysis) |
| Parsing | python-hcl2, PyYAML, regex fallback |
| Auth | bcrypt, PyJWT |
| Async | httpx, asyncio |

## Quick Start

### Prerequisites

- Python 3.10+
- Node.js 18+
- MongoDB 7+ (running on localhost:27017)
- An OpenRouter API key (free tier available)

### 1. MongoDB

Make sure MongoDB is running locally:

```bash
mongod --dbpath /data/db
# or via Docker:
docker run -d -p 27017:27017 mongo:7
```

### 2. Backend Setup

```bash
cd backend
python -m venv venv
# On Windows: venv\Scripts\activate
# On Mac/Linux: source venv/bin/activate
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your OpenRouter API key:
# OPENROUTER_API_KEY=sk-or-v1-xxxxxxxxxxxx

# Run the server (auto-reload enabled)
python run.py
```

The API starts at http://localhost:8000. Auto-generated docs at http://localhost:8000/docs.

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Opens at http://localhost:5173.

### Docker Setup

```bash
docker compose up
```

## End-to-End Test (Demo)

Here is a complete walkthrough using the provided example Terraform file:

```bash
# 1. Register a user
curl -s -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"name":"demouser","email":"demo@example.com","password":"demo123"}'

# 2. Create a project
curl -s -X POST http://localhost:8000/projects \
  -H "Content-Type: application/json" \
  -d '{"name":"Demo AWS Infra","description":"Example AWS VPC with EC2 and RDS","infrastructure_type":"terraform"}'

# 3. Upload Terraform files
# (Replace {project_id} with the ID returned from step 2)
curl -s -X POST "http://localhost:8000/projects/{project_id}/upload" \
  -F "files=@examples/main.tf"
# → 9 resources parsed, 9 relationships detected

# 4. Check security analysis
curl -s "http://localhost:8000/analytics/security/{project_id}"
# → Score: 82/100, 4 risks (3 high: public SG/EC2/RDS, 1 medium: unencrypted RDS)

# 5. Check Infrastructure DNA
curl -s "http://localhost:8000/analytics/dna/{project_id}"
# → Overall: 65/100, Level: "High Risk" (across 14 dimensions)

# 6. Ask the AI about your infrastructure
curl -s -X POST "http://localhost:8000/chat" \
  -H "Content-Type: application/json" \
  -d "{\"project_id\":\"{project_id}\",\"message\":\"Summarize my infrastructure and its main security risks\"}"
# → AI returns a detailed analysis citing specific resources

# 7. Generate documentation
curl -s -X POST "http://localhost:8000/documentation/generate/{project_id}?doc_type=full"
# → Auto-generated architecture document

# 8. Get analytics overview
curl -s "http://localhost:8000/analytics/overview/{project_id}"
# → Resource count, security score, DNA score in one call
```

### Expected Results (from verified E2E test)

With `examples/main.tf` (AWS VPC + 2 subnets + IG + route table + SG + EC2 + RDS):

| Metric | Result |
|--------|--------|
| Resources parsed | 9 |
| Relationships detected | 9 |
| Security score | 82/100 |
| Security risks | 4 (3 high, 1 medium) |
| DNA overall score | 65/100 |
| DNA level | High Risk |
| AI chat | Returns formatted risk table with specific resources |
| Doc generation | ~1000 chars of auto-generated content |

## Project Structure

```
cloudmind/
├── backend/
│   ├── app/
│   │   ├── api/endpoints/     # API routes (auth, projects, resources, graph, chat, analytics, documentation, health)
│   │   ├── auth/              # JWT authentication + bcrypt
│   │   ├── chat/              # AI engine (OpenRouter chat, RAG, documentation gen, report gen)
│   │   ├── config/            # Settings (env-driven via pydantic-settings)
│   │   ├── database/          # MongoDB (Motor) and ChromaDB connections
│   │   ├── models/            # Pydantic models (User, Project, Resource, Chat, Analytics, Report)
│   │   ├── schemas/           # API response helper functions (serialize ObjectId automatically)
│   │   ├── parser/            # Infrastructure parsers
│   │   │   ├── base/          # BaseParser, ParsedResource, ParsedRelationship, ParserOrchestrator
│   │   │   ├── terraform/     # HCL2 parser with regex fallback
│   │   │   ├── docker/        # Docker Compose YAML + Dockerfile parsers
│   │   │   ├── kubernetes/    # Kubernetes manifest parser
│   │   │   ├── helm/          # Helm chart parser
│   │   │   └── cloudformation/# CloudFormation YAML/JSON parser
│   │   ├── graph/             # Knowledge Graph (NetworkX: build, community, centrality, SPOF)
│   │   ├── embeddings/        # Sentence Transformers + ChromaDB vector search
│   │   ├── security/          # Security vulnerability analyzer (ports, IAM, public resources, encryption)
│   │   ├── analytics/         # Infrastructure DNA calculator (14 dimensions)
│   │   ├── reports/           # Markdown report generator
│   │   ├── services/          # InfrastructureService orchestrator
│   │   ├── workers/           # Celery background workers
│   │   └── main.py            # FastAPI app with CustomJSONResponse for ObjectId handling
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── pages/             # 10 pages: Dashboard, Projects, ProjectDetail, Explorer, Graph, Chat, Security, Reports, Docs, Settings
│   │   ├── components/layout/ # Sidebar, TopBar
│   │   ├── layouts/           # AppLayout with sidebar navigation
│   │   ├── services/          # Axios API client with all endpoint wrappers
│   │   ├── types/             # TypeScript interfaces matching backend models
│   │   └── styles/            # TailwindCSS globals + dark theme
│   └── package.json
├── docker/
│   ├── Dockerfile.backend
│   ├── Dockerfile.frontend
│   └── nginx/default.conf
├── examples/
│   ├── main.tf                # Example AWS Terraform (VPC, subnets, EC2, RDS)
│   └── ...                    # Kubernetes, Docker, Helm examples
├── docker-compose.yml
├── .env.example
└── README.md
```

## API Endpoints

### Health
| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | System health (api, database, chromadb) |

### Auth
| Method | Path | Description |
|--------|------|-------------|
| POST | `/auth/register` | Register (name, email, password) |
| POST | `/auth/login` | Login (email, password) |
| POST | `/auth/refresh` | Refresh access token |
| GET | `/auth/me` | Current user info |

### Projects
| Method | Path | Description |
|--------|------|-------------|
| POST | `/projects` | Create project |
| GET | `/projects` | List projects (paginated) |
| GET | `/projects/{id}` | Get project details |
| DELETE | `/projects/{id}` | Delete project + all related data |
| POST | `/projects/{id}/upload` | Upload infrastructure files (multipart) |

### Resources
| Method | Path | Description |
|--------|------|-------------|
| GET | `/resources?project_id=` | List resources (paginated, filterable by type) |
| GET | `/resources/types?project_id=` | Resource type counts |
| GET | `/resources/{id}` | Get resource details |
| GET | `/resources/{id}/relationships` | Get dependencies and consumers |

### Knowledge Graph
| Method | Path | Description |
|--------|------|-------------|
| GET | `/graph/project/{id}` | Full graph nodes + edges |
| GET | `/graph/project/{id}/summary` | Graph metrics |
| GET | `/graph/resource/{id}` | Resource neighborhood |
| GET | `/graph/communities/{project_id}` | Community detection |
| GET | `/graph/central/{project_id}` | Centrality analysis |
| GET | `/graph/spof/{project_id}` | Single points of failure |

### AI Chat
| Method | Path | Description |
|--------|------|-------------|
| POST | `/chat` | Send message (auto-creates session) |
| POST | `/chat/sessions` | Create session |
| GET | `/chat/sessions` | List sessions |
| GET | `/chat/sessions/{id}` | Get session |
| DELETE | `/chat/sessions/{id}` | Delete session |
| GET | `/chat/sessions/{id}/messages` | Get conversation history |

### Analytics
| Method | Path | Description |
|--------|------|-------------|
| GET | `/analytics/dna/{project_id}` | Infrastructure DNA (14 dimensions) |
| GET | `/analytics/security/{project_id}` | Security analysis with risks |
| GET | `/analytics/recommendations/{project_id}` | Actionable recommendations |
| GET | `/analytics/overview/{project_id}` | Combined overview (resources, security, DNA) |
| GET | `/analytics/report/{project_id}?report_type=` | Generate report (summary, security, dna) |

### Documentation
| Method | Path | Description |
|--------|------|-------------|
| POST | `/documentation/generate/{project_id}?doc_type=` | Generate docs (full, overview, architecture, resources, security, dependencies) |
| GET | `/documentation/{project_id}` | Get saved documentation |

## Infrastructure DNA Scoring

The DNA calculator evaluates your infrastructure across 14 dimensions, each scored 0-100:

| Category | What It Measures |
|----------|-----------------|
| **Security** | Open ports, public resources, encryption, IAM hardening |
| **Scalability** | Auto-scaling groups, load balancers, caching, CDN |
| **Availability** | Multi-AZ deployment, health checks, replication, backups |
| **Performance** | Compute sizing, caching, CDN, load distribution |
| **Cost Efficiency** | Instance right-sizing, idle resources, reserved instances |
| **Maintainability** | Module structure, naming conventions, code organization |
| **Documentation** | README, resource descriptions, inline comments |
| **Automation** | IaC usage, CI/CD readiness, containerization |
| **Monitoring** | CloudWatch, logging, alerts, distributed tracing |
| **Disaster Recovery** | Backups, snapshots, cross-region replication, failover |
| **Networking** | VPC design, subnets, routing, security groups, NACLs |
| **Operational Readiness** | Runbooks, health checks, deployment strategies |
| **Reliability** | Redundancy, fault tolerance, error handling |
| **Compliance** | Encryption at rest/transit, audit logging, data residency |

The **overall score** is a weighted average. Levels: Excellent (90+), Good (75-89), Fair (60-74), Poor (40-59), High Risk (<40).

## Troubleshooting

### ObjectId Serialization Errors
If you see `Unable to serialize unknown type: <class 'bson.objectid.ObjectId'>`, the backend already has a fix in place — all API responses pass through a recursive `serialize()` function that converts ObjectId to strings. This happens automatically at the `api_response()` / `paginated_response()` helper level.

### OpenRouter 404
The default model is `openrouter/free` which auto-routes to available free models. If you get a 404, your API key may not have access. Set a specific model in `backend/.env`:
```
OPENROUTER_MODEL=google/gemma-4-26b-a4b-it:free
```

### bcrypt Errors
If you see `password cannot be longer than 72 bytes`, make sure `passlib` is not installed alongside `bcrypt>=4.0`. The backend uses `bcrypt` directly (not passlib) to avoid this incompatibility.

### MongoDB Not Found
Ensure MongoDB is running on `localhost:27017`. You can override in `backend/.env`:
```
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB_NAME=cloudmind
```

## Example: Parsing Other Formats

The parser auto-detects file types by extension:
- `.tf` → Terraform (HCL2)
- `.yml`/`.yaml` → checked for Kubernetes, Docker Compose, CloudFormation signatures
- `Dockerfile` → Dockerfile parser
- `Chart.yaml` → Helm chart parser
- `.json` → CloudFormation JSON

## Future Roadmap

- **Phase 2**: Live cloud integration (AWS, Azure, GCP), cost APIs, real-time sync
- **Phase 3**: GitHub/GitLab integration, PR review, drift detection, compliance scanning
- **Phase 4**: Multi-agent AI, infrastructure simulation, team collaboration, enterprise SaaS

## License

MIT
