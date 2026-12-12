# StockMind AI — Render Deployment

## Blueprint resources

The root `render.yaml` provisions the following in Singapore:

| Resource | Render type | Configuration |
|---|---|---|
| `stockmind-ai-api` | Python web service | Starter plan |
| `stockmind-ai-web` | Static site | Free CDN hosting |
| `stockmind-ai-db` | PostgreSQL | Basic 256 MB, PostgreSQL 16 |
| Model artifact disk | Persistent disk | 1 GB mounted at `/var/data` |

The API's database URL is normalized automatically from Render's `postgres://` / `postgresql://` connection string to SQLAlchemy's explicit `postgresql+psycopg://` dialect.

## Deploy

1. Push the extracted project folder to a GitHub repository.
2. In the Render dashboard, select **New → Blueprint**.
3. Connect the repository containing `render.yaml`.
4. Review the resources and current charges before applying.
5. Apply the Blueprint and wait for both services to deploy.
6. Open `https://stockmind-ai-web.onrender.com` and register a user.

## Environment and secrets

Render generates `JWT_SECRET_KEY` and injects `DATABASE_URL` from the managed database. No API keys are required for the default offline/lexicon configuration. Do not add secrets to the repository or frontend build variables.

## Live acceptance checks

- API liveness: `https://stockmind-ai-api.onrender.com/api/health`
- API readiness: `https://stockmind-ai-api.onrender.com/api/ready`
- Frontend: `https://stockmind-ai-web.onrender.com`

Readiness must report a connected database. Then register/login, synchronize actual historical market data, inspect indicators, and evaluate a model. Model artifacts must persist under `/var/data/stockmind-artifacts` after a redeploy.

## Important limitations

- This is a first hosted deployment, not a high-availability setup.
- The chosen Starter API and Basic database are paid resources. Verify Render's current prices before applying the Blueprint.
- Free Postgres expires after 30 days; this Blueprint intentionally avoids it.
- Live market-provider behavior and LLM-provider behavior must be tested after deployment.
- The LLM starts disabled. Add provider credentials only in the Render API service's secret environment settings.
