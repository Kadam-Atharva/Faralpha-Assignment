# Flask + MongoDB on Kubernetes (Minikube)

This repository holds my configuration for running a Python Flask REST API that has an authenticated MongoDB as its database within my local Minikube Kubernetes environment.

The Flask app exposes two endpoints:
- `GET /` — returns a welcome message along with the current date and time.
- `GET /data` and `POST /data` — reads documents from and inserts JSON documents into the `data` collection inside the `flask_db` database.

---

## Project Structure

```text
flask-mongodb-app/
├── app.py                      # Flask app with authenticated MongoDB connection logic
├── requirements.txt            # Python dependencies
├── Dockerfile                  # Container image definition for Flask
├── .env                        # Local environment file (not used inside K8s)
└── k8s/
    ├── mongo-secret.yaml       # Secret holding MongoDB username and password
    ├── mongo-pv-pvc.yaml       # PersistentVolume and PersistentVolumeClaim for /data/db
    ├── mongo-statefulset.yaml  # MongoDB StatefulSet (auth enabled) + ClusterIP Service
    ├── flask-deployment.yaml   # Flask Deployment (2 replicas) + NodePort Service
    └── flask-hpa.yaml          # HorizontalPodAutoscaler (2 to 5 replicas at 70% CPU)
```

---

## Prerequisites

- **Docker Desktop** (running on Windows)
- **Minikube** (`v1.37+`)
- **kubectl**
- **Docker Hub account** (used here: `atharva4245`)

*(Note on local Python setup: A virtual environment was used (`venv`), which allows separating project-specific packages from the global installation of Python. It avoids version problems between different projects and ensures that the `requirements.txt` file is reproducible.)*

---

## 1. Building and Pushing the Docker Image

The `Dockerfile` uses `python:3.12-slim`, installs dependencies from `requirements.txt`, copies `app.py`, exposes port `5000`, and runs the server on `0.0.0.0:5000`.

From inside `flask-mongodb-app`:

```powershell
# Build the image
docker build -t atharva4245/flask-mongodb-app:v1 .

# Log in to Docker Hub and push the image
docker login -u atharva4245
docker push atharva4245/flask-mongodb-app:v1
```

If you want Minikube to use the local image directly without pulling from Docker Hub:

```powershell
minikube image load atharva4245/flask-mongodb-app:v1
```

---

## 2. Deploying to Minikube (Windows PowerShell)

### Step 1: Start Minikube and enable Metrics Server
HPA needs `metrics-server` running so Kubernetes can read pod CPU usage:

```powershell
minikube start --driver=docker
minikube addons enable metrics-server
kubectl get nodes
```

### Step 2: Apply the Kubernetes manifests
Make use of the resources in that sequence so that Secret, Storage, and Database are available before Flask pods can communicate with them:

```powershell
kubectl apply -f k8s\mongo-secret.yaml
kubectl apply -f k8s\mongo-pv-pvc.yaml
kubectl apply -f k8s\mongo-statefulset.yaml
kubectl apply -f k8s\flask-deployment.yaml
kubectl apply -f k8s\flask-hpa.yaml
```

Check that everything is up:

```powershell
kubectl get pods,svc,pv,pvc,hpa
```

Wait until `mongodb-0` and both `flask-app-*` pods show `1/1 Running` and `mongodb-pvc` shows `Bound`.

### Step 3: Access the Flask application locally
Because Minikube runs inside a Docker container on Windows, `minikube service` opens a local tunnel to the `NodePort` (`30080`):

```powershell
minikube service flask-service --url
```

Keep that PowerShell window open and use the `http://127.0.0.1:<port>` URL it prints.

---

## 3. How Authentication & Database Connection Are Configured

`mongodb://<MONGO_USER>:<MONGO_PASSWORD>@mongodb-service:27017/flask_db?authSource=admin`

`authSource=admin` is required because root users created by `MONGO_INITDB_ROOT_*` are stored in the `admin` database.

## 4. How DNS Resolution Works in Kubernetes

Kubernetes runs CoreDNS inside the `kube-system` namespace to handle internal DNS. Every pod's `/etc/resolv.conf` points to CoreDNS with cluster search domains such as `default.svc.cluster.local`.

When `mongodb-service` is created in the `default` namespace, CoreDNS creates a DNS record:

`mongodb-service.default.svc.cluster.local -> ClusterIP of mongodb-service`

Since both the Flask pods and `mongodb-service` live in the `default` namespace, Flask can connect simply using `mongodb-service:27017`. Even if `mongodb-0` restarts and gets a new pod IP, the service name and ClusterIP stay the same.

## 5. Resource Requests and Limits

Both `flask-app` and `mongodb` pods are configured with:
- Requests: `cpu: 200m` (`0.2` CPU), `memory: 250Mi`
- Limits: `cpu: 500m` (`0.5` CPU), `memory: 500Mi`

Why they are used:
- Requests reserve minimum CPU and memory so the scheduler only places pods on nodes that have enough space. HPA also calculates CPU percentage against the CPU request (`70%` of `200m` = `140m`).
- Limits cap maximum usage so one busy or leaking container cannot take down other pods on the node. Exceeding the CPU limit causes CPU throttling; exceeding the memory limit causes `OOMKilled`.

## 6. Design Choices & Alternatives

- StatefulSet vs Deployment for MongoDB: I used a `StatefulSet` (`mongodb`) instead of a `Deployment` because databases need a predictable pod identity (`mongodb-0`), ordered startup/shutdown, and consistent volume binding.
- ClusterIP vs NodePort/LoadBalancer for MongoDB: I used `ClusterIP` for `mongodb-service` so MongoDB is only reachable inside the cluster. `NodePort` or `LoadBalancer` would expose the database externally, which is not safe. (For a multi-replica MongoDB setup, a headless service with `clusterIP: None` would be used instead.)
- NodePort vs LoadBalancer/Ingress for Flask: I used `NodePort` (`30080`) for `flask-service` because it works directly on Minikube without setting up an Ingress controller or extra tunnel configuration.
- Secret vs ConfigMap for credentials: I used a Kubernetes `Secret` (`mongodb-secret`) instead of a `ConfigMap` or plain environment variables so passwords stay separate from the deployment YAML.
- Explicit PV + PVC vs dynamic `volumeClaimTemplates`: I created `mongodb-pv` and `mongodb-pvc` (`storageClassName: manual`, `hostPath: /mnt/data/mongodb`) mounted at `/data/db` so the PV and PVC setup is explicit and easy to check with `kubectl get pv,pvc`. On a multi-node cloud cluster, a cloud `StorageClass` with `volumeClaimTemplates` would be a better choice.

## 7. Testing Scenarios & Issues Faced

### Testing `/` and `/data` Endpoints

Replace `<port>` with the port printed by `minikube service flask-service --url`:

```powershell
curl.exe http://127.0.0.1:<port>/
curl.exe -X POST -H "Content-Type: application/json" -d '{\"sampleKey\":\"sampleValue\"}' http://127.0.0.1:<port>/data
curl.exe http://127.0.0.1:<port>/data
```

![API Endpoints Test](flask-mongodb-app/images_p/Screenshot%202026-12-08%20121015.png)

### Testing MongoDB Persistence

Delete the MongoDB pod and check that the data is still present after the StatefulSet recreates `mongodb-0`:

```powershell
kubectl delete pod mongodb-0
kubectl get pods -w
curl.exe http://127.0.0.1:<port>/data
```

![MongoDB Persistence Test](flask-mongodb-app/images_p/Screenshot%202026-12-08%20114549.png)

### Testing HPA Autoscaling

Generate load inside the cluster against `flask-service` and watch HPA scale `flask-app` from 2 up to 5 replicas when CPU crosses 70%:

```powershell
kubectl run -it --rm load-generator --image=busybox:1.36 --restart=Never -- /bin/sh -c "while true; do wget -q -O- http://flask-service:5000/; done"
```

In another PowerShell window:

```powershell
kubectl get hpa -w
kubectl get pods -w
```

![HPA Autoscaling Test](flask-mongodb-app/images_p/Screenshot%202026-12-08%20114455.png)

### Issues Encountered

- Flask/Werkzeug error on Python 3.14: Running the old pinned versions (`Flask==2.0.2`, `Werkzeug==2.0.3`) on Python 3.14 failed with `AttributeError: module 'ast' has no attribute 'Str'`. I updated `requirements.txt` to `Flask>=3.0.0`, `Werkzeug>=3.0.0`, `pymongo>=4.6.0`, and `python-dotenv>=1.0.0`, and used `python:3.12-slim` in the `Dockerfile`.
- PowerShell environment variables: Using `set FLASK_APP=app.py` does not set environment variables in PowerShell (`$env:FLASK_APP="app.py"` is needed), and adding `load_dotenv()` in `app.py` makes `.env` load reliably.
- Minikube startup and registry access: Running `kubectl apply` before `minikube start` finished gave connection refused on `127.0.0.1`. Also Minikube logged a warning reaching `registry.k8s.io` from inside the container, so `minikube image load` was useful to load locally built/pulled images directly.

![Docker Hub](flask-mongodb-app/images_p/Screenshot%202026-12-08%20114634.png)

![Deployment image](flask-mongodb-app/images_p/Screenshot%202026-12-08%20114415.png)
