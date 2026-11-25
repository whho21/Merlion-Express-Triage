# Hosting options: course demo and portfolio

**Version:** 1.3 · **Date:** 25 Nov 2026 (SGT)

## 1. Recommendation

Run the assessed demo on the laptop with React, FastAPI, MySQL 8 and local evidence files. The configured answer flow needs connectivity to the course LLM endpoint. For a hosted portfolio, use **Railway Hobby with one React/FastAPI service and one private MySQL service**, each with its own volume. Set aside **US$20–35/month** as an infrastructure planning allowance for low traffic, with model use, backups, domain and taxes budgeted separately.

**GitHub Pages** is the zero-hosting-cost choice for a static sample. **DigitalOcean or AWS Lightsail** offers a predictable base bill if you want to administer a VM. Use synthetic records, files and images for any hosted portfolio, with credentials separate from the course account.

## 2. Local demo versus hosted portfolio

| Concern | Local demo | Hosted portfolio |
| --- | --- | --- |
| Access | Presenter uses the local browser and laptop. | Visitors reach an HTTPS address independently of the laptop. |
| Frontend | Vite serves React and proxies `/api` to FastAPI. | Build React with Vite and serve it on the API origin, or configure an external API URL. |
| Backend | Python/FastAPI runs locally with Uvicorn. | A container or Python service runs the live app factory with health checks and restart policy. |
| MySQL | MySQL 8 uses the existing Docker volume. | A private MySQL 8 service or container uses durable storage. Keep the Case Log tables and Weekly Insights views. |
| Evidence and sessions | Local `data/`, `output/unstructured/` and SQLite in `output/api/`. | Publish a versioned synthetic source bundle and persist derived files and sessions on the API host. |
| LLM access | Course endpoint, credentials and allowance. | Independently authorised endpoint and key, with a separate usage budget. |
| Availability | Depends on the laptop, internet connection and presenter. | Depends on the selected service, usage and renewal. |
| Data | The ignored course package stays local. | Use fictional records, images, policy documents and other evidence. |
| Cost | Existing hardware and course API allowance. | Compute, database, storage, transfer and inference. Add any domain and backup charges. |

## 3. React versus Streamlit

| Aspect | React + FastAPI | Streamlit + Python |
| --- | --- | --- |
| Project fit | Reuses the complaint UI, citations and Weekly Insights. | Requires a new UI for the flows you want to demonstrate. |
| Hosted runtime | Vite builds static files. FastAPI needs Python compute. Both can share one host. | Streamlit itself runs as a Python server and can call FastAPI or reuse Python modules. |
| MySQL | FastAPI connects over the private network. | A server-side SQL connection or a separate FastAPI host connects to external MySQL. |
| Evidence and sessions | Reuse the existing API paths and persist its output directory. | Package synthetic fixtures for a sample. Put mutable evidence and durable sessions on the backend host or an external store. |
| Free option | GitHub Pages or Render can serve static assets. | Community Cloud runs the Streamlit UI for free, with resource and idle limits. |
| Portfolio fit | Demonstrates the existing full stack and its frontend interactions. | Useful for a separate, smaller Python or analytics demo. |
| Reuse | Keep the existing screens and API contracts. | Reuse the FastAPI endpoints or independent Python service modules. |

Keep React and FastAPI for this portfolio. [Streamlit SQL connections](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data)

## 4. Hosting options and recurring cost

Prices are USD list prices checked on 25 Nov 2026. The examples assume low traffic and exclude model usage, backups, taxes, domain and any transfer overages.

| Option | Free account or free service | Paid stack and monthly cost | Best fit |
| --- | --- | --- | --- |
| **Demo laptop** | Uses existing local software and hardware. | No hosting bill. Remote LLM use follows the course allowance or your model provider’s terms. | Assessed demo. |
| **Railway** | Free plan includes US$1/month usage credit and one 0.5 GB volume per project. The trial has separate time-limited credits. | Hobby US$5 minimum for one developer. Pro US$20 minimum for a team. Usage above the included amount is metered. | Recommended live portfolio. |
| **Render** | US$0 Hobby workspace, static sites and limited free web compute. | FastAPI from US$7 + private MySQL from US$7 + disks at US$0.25/GB. Example: **US$17/month** for two entry instances and 12 GB of disks, subject to sizing. | Live portfolio with separately priced compute and disks. |
| **DigitalOcean Droplet** | US$5 signup credit for the first team, expiring after 90 days. A payment method is required to create resources. | **US$24/month** for Basic Linux, 4 GiB RAM and 2 vCPUs. Self-hosted MySQL shares the VM. | Predictable base bill and direct server control. |
| **AWS Lightsail instance** | Eligible AWS credits can offset charges for a limited period. | **US$24/month** for the listed Linux public IPv4 bundle with 4 GB RAM and 2 vCPUs. Self-hosted MySQL shares the VM. | Similar VM deployment on AWS. |
| **GitHub Pages** | Free for a public repo on GitHub Free. | **US$0 hosting** for a static sample. For live mode, pay separately for the API, data persistence and model usage. | Case study or sample UI. |
| **Streamlit Community Cloud** | Free for Streamlit app compute. | External costs for MySQL, durable storage and LLM use. A separate live FastAPI service also needs hosting. | A simplified Python demo. |
| **Separate managed MySQL** | No ongoing free MySQL tier in the plans compared here. | DigitalOcean single-node MySQL from **US$15/month**. Lightsail standard MySQL starts at **US$15** without data encryption at rest or **US$30** with encryption. Add app compute and storage. | Reduces database administration when the extra bill is justified. |

## 5. How each platform supports the stack

| Option | React/Vite and FastAPI | MySQL 8 | JSONL, index and SQLite sessions | LLM answer flow |
| --- | --- | --- | --- | --- |
| **Demo laptop** | Vite and Uvicorn run locally. | Existing Compose service and database volume. | Originals and derived files stay on the laptop. | FastAPI calls the course endpoint. |
| **Railway** | One app service serves the React build and FastAPI. | Private MySQL service with a database volume. | Separate app volume mounted at the working directory’s `output/`. | App service calls the configured provider. |
| **DigitalOcean or Lightsail VM** | Compose runs a reverse proxy, the React build and FastAPI. | Private Compose network and a database volume. | App bind mount and off-VM backups. | API container calls the provider over HTTPS. |
| **Render** | Paid FastAPI web service with the React build, or a separate React static site. | Paid private MySQL service with a disk. | A second disk on the API service. | API service uses server-side model settings. |
| **GitHub Pages** | Serves the React build. Live mode needs a separate API host. | External to Pages. | Static fixtures on Pages. Live state on the API host. | External API host in live mode. |
| **Streamlit Community Cloud** | Runs a Streamlit UI. The existing React/FastAPI app needs another host. | External MySQL or access through FastAPI. | Package read-only fixtures. Keep durable writes external. | Streamlit or FastAPI can call a model with server-side credentials. |
| **Separate managed MySQL** | App runs on a VM or compatible app host. | Managed instance in a reachable private network where supported. | Remains on the API host. | Remains in FastAPI. |

### Demo laptop

Use the existing [local API setup](../../backend/api_service/backend_API_setup.md) and MySQL volume. Keep the source package, JSONL, index and SQLite session store on disk. Model-dependent wording uses the class endpoint when available. A reviewed fallback covers answer phrasing if the endpoint fails.

### Railway

The Free plan’s single volume cannot cover both the app files and MySQL in this layout. Use **Hobby** for a solo portfolio. For scale, note that a service with an attached volume cannot use replicas and has brief downtime on redeploy. A 30-day example averaging 1.5 GB RAM, 0.1 vCPU and 2 GB of used volume storage across both services is **about US$17.32 before transfer and extras** at listed rates. Measure your workload before sizing the services. [Plans and rates](https://railway.com/pricing) · [Volume limits](https://docs.railway.com/volumes/reference)

| Component | Railway arrangement |
| --- | --- |
| Public entry | Expose only the app over Railway HTTPS. A custom domain is optional. |
| Application | Build React into the release. Serve the built files and FastAPI under one origin. Route `/api/` ahead of the React fallback. |
| Database | Run MySQL 8 with `/var/lib/mysql` on its own volume. Disable public database access and give the API a restricted account. |
| Durable state | Mount the app volume at `/app/output` if the working directory is `/app`. Keep the SQLite session file there. |
| Evidence | Seed the app volume at runtime. Keep the synthetic source bundle at matching `data/` paths outside the public frontend directory. |
| Ingestion | Prepare the evidence bundle before release. Build the TF-IDF index against the same source version. |
| Model service | Set credentials, request limits and a spend cap on the app service. |
| Public sample mode | Offer labelled fixture results for visitors to try without live model charges. |
| Recovery | Keep SQL exports and evidence backups. Verify that sessions, citations and weekly reporting still work after restore. |

[MySQL template](https://docs.railway.com/databases/mysql) · [Private networking](https://docs.railway.com/networking/private-networking) · [Volume mount timing](https://docs.railway.com/volumes)

### Render

A free Hobby account can publish the React build as a static site and run an API prototype. The free API spins down after 15 minutes idle and cannot persist local writes. For the full app use one paid FastAPI web service and one paid private MySQL service, each with its own disk, in the same region. The **US$17/month** example uses 512 MB entry instances, 2 GB for app files and 10 GB for MySQL. Check memory and disk usage with the synthetic bundle before choosing a size. [Free limits](https://render.com/docs/free) · [MySQL setup](https://render.com/docs/deploy-mysql) · [Pricing](https://render.com/pricing/)

### DigitalOcean Droplet

Use a Linux VM with a reverse proxy and Compose. Keep MySQL on the internal Docker network and store `output/` and the database in separate mounts. A 4 GiB / 2 vCPU Basic Droplet is **US$24/month** with 80 GiB included SSD. The 2 GiB / 1 vCPU option is **US$12/month** if measurements show enough headroom for the API and MySQL. The owner handles patching, TLS, SQL exports and off-VM restores. Signup credit is one-time and powering off a reserved Droplet does not end billing. [VM pricing](https://www.digitalocean.com/pricing/droplets) · [Billing](https://docs.digitalocean.com/products/droplets/details/pricing/) · [Signup credit](https://docs.digitalocean.com/platform/billing/signup-credit/)

### AWS Lightsail instance

Use the same Compose arrangement on the **US$24/month** Linux public IPv4 bundle, with 4 GB RAM, 2 vCPUs and 80 GB SSD. Expose the HTTPS reverse proxy and keep MySQL on the Compose network. Back up both the app output and SQL to separate storage. Check billing for snapshots, additional storage and transfers in your region. [Lightsail pricing](https://aws.amazon.com/lightsail/pricing/)

### GitHub Pages

Use `npm run build:demo` with fictional fixtures. Set Vite’s base path for a repository project site and publish only the static build. The standalone site is **US$0 with a public repo on GitHub Free** and does not need a model key. If the UI connects to a live API, host FastAPI, MySQL and persistent app files separately. Set `VITE_API_BASE_URL` at build time and extend the API’s localhost-only CORS configuration to allow the Pages origin. [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)

### Streamlit Community Cloud

A free Streamlit account can run a separate Python UI from a GitHub repo. Apps sleep after 12 hours without traffic. Use bundled synthetic fixtures for a standalone demo. For live triage, a Streamlit UI can call an externally hosted FastAPI service, which keeps MySQL connections, evidence checks and durable sessions together. The external host and model provider bill separately. [Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud) · [App limits and sleep](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)

### Separate app compute and managed MySQL

Run FastAPI and its app volume on your chosen host. Set `CAPSTONE_DB_*` to a compatible managed MySQL 8 instance, prefer private network access and verify the loader and reporting views with a restricted account. DigitalOcean’s single-node plan starts at **US$15/month**. Lightsail’s **US$30/month** standard plan includes data encryption at rest. Those are database-only costs. The JSONL, index, SQLite and LLM flow remain on the app host. [DigitalOcean MySQL](https://docs.digitalocean.com/products/databases/mysql/details/pricing/) · [Lightsail managed databases](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-databases.html) · [Lightsail pricing](https://aws.amazon.com/lightsail/pricing/)

## 6. What must persist

| Component | Hosting arrangement |
| --- | --- |
| **MySQL 8** | For self-hosted MySQL, persist `/var/lib/mysql`. Seed orders, Case Log tables and weekly views. Keep independent SQL backups. [Seed inputs](../../database/createdb_seed_sql_data.md) · [Case Log loader](../../database/case_log_loader.md) |
| **Evidence, logs and sessions** | Persist `output/unstructured/` JSONL, manifests, index and usage logs, plus `output/api/sessions.sqlite3`. Preserve the original synthetic images, documents, workbook and GPS file at the matching `data/` paths so the API can verify citations. [Evidence setup](../../backend/unstructured/README.md) |
| **LLM answer flow** | Preserve server-side `CAPSTONE_ANSWER_MODEL`, `OPENAI_BASE_URL` and `OPENAI_API_KEY` across redeploys. The model can select phrasing for the saved assessment. App rules determine the outcome, with reviewed default wording on a model failure. Use a provider’s free allowance only if the selected model and quota cover expected usage. Otherwise budget its published token rates separately from hosting. [API setup](../../backend/api_service/backend_API_setup.md) |

For local image processing, extract fields with local OCR or manual review, validate them and prepare compatible JSONL and manifests. **TF-IDF indexes the extracted text.** Set `A_EMBED_MODEL=local-tfidf-chargram-v1` and rebuild the index locally. The hosted app can use the resulting synthetic bundle without a remote image extraction or embedding call. Its answer flow can still call the configured LLM.

## 7. Deployment checks

1. Run `npm run build:live` from `frontend/`. Use the `backend.api_service.app:create_live_app` Uvicorn factory. Serve the frontend and API on one origin where possible and connect MySQL privately.
2. Load the synthetic package and evidence outputs. Verify triage, citations, session recovery, Weekly Insights and the answer fallback.
3. Restart and redeploy. Verify database, evidence and session persistence, then test a backup restore.

## Version history

| Version | Date (SGT) | Changes |
| --- | --- | --- |
| 1.3 | 25 Nov 2026 | Restored the deployment and UI comparison tables and expanded each platform’s stack fit, free account limits and cost. |
| 1.2 | 25 Nov 2026 | Compared each host against the application stack and documented the deployment and cost trade-offs. |
| 1.1 | 25 Nov 2026 | Simplified hosting choices. Defined durable MySQL, JSONL and session storage, model access, and local image preparation with TF-IDF indexing. |
| 1.0 | 15 Nov 2026 | Initial hosting comparison and local demo / Railway portfolio recommendation. |
