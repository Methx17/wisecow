# Wisecow on Kubernetes

**Methesh Shetty · AccuKnox DevOps assessment**

This project packages the [Wisecow shell server](https://github.com/nyrahul/wisecow) in a Debian container running as UID 10001. Each request returns a fortune formatted by cowsay. Traefik handles TLS, and two Python utilities check host resources and application availability.

## Architecture

```mermaid
flowchart TD
    A[GitHub Actions] -->|Publish| B[GitHub Container Registry]
    B -->|Automatic deploy by digest| I[Temporary kind cluster on GitHub Actions]
    B -->|Manual pull and load| C[Minikube image store]
    C --> D[Wisecow Pod on port 4499]
    E[Client on localhost port 8443] -->|HTTPS port forward| F[Traefik on port 443]
    G[wisecow-tls Secret] --> F
    F -->|HTTP| H[Wisecow Service on port 80]
    H --> D
```

[View current workflow results](https://github.com/Methx17/wisecow/actions/workflows/docker-image.yml)

GitHub Actions builds pull requests and publishes images on pushes to main and manual runs. The workflow tags each published build with the full commit SHA and `latest`. After a successful push build on main, the deploy job pulls the published digest, loads it into a temporary kind cluster, applies the Deployment and Service, waits for rollout and checks the response through port forwarding. The runner discards this cluster when the job ends. TLS is tested separately on Minikube. Deployment to Minikube is manual. An unchanged `latest` reference with `IfNotPresent` can reuse a cached image.

## Run locally

```bash
git clone https://github.com/Methx17/wisecow.git
cd wisecow
```

Run commands from the repository root in Windows Git Bash with Docker Desktop in Linux container mode. Install Minikube, kubectl, Helm, OpenSSL, curl and Python. The local deployment uses the default namespace on the minikube context.

```bash
minikube start --driver=docker
kubectl config current-context
kubectl get nodes
```

Confirm the context is minikube and the node is Ready. Build from source to run without registry access.

```bash
docker build -t wisecow:local .
minikube image load wisecow:local
kubectl set image -f k8s/deployment.yaml wisecow=wisecow:local --local -o yaml | kubectl apply -f -
kubectl apply -f k8s/service.yaml
kubectl rollout status deployment/wisecow --timeout=120s
kubectl get pods -l app=wisecow -o wide
```

After creating the Deployment and Service above, switch to a published build if desired. To deploy a published build, use a commit whose image workflow succeeded. For private packages, sign in with an authorized GitHub username and a read-only package token at the password prompt.

```bash
docker login ghcr.io
IMAGE="ghcr.io/methx17/wisecow:$(git rev-parse HEAD)"
docker pull "$IMAGE" && minikube image load "$IMAGE" &&
kubectl set image deployment/wisecow wisecow="$IMAGE"
kubectl rollout status deployment/wisecow --timeout=120s
```

## HTTPS through Traefik

Install the chart version used for the demo.

```bash
helm repo add traefik https://traefik.github.io/charts
helm repo update
helm upgrade --install traefik traefik/traefik --version 43.4.0 -n traefik --create-namespace --set service.spec.type=ClusterIP --wait
```

For a fresh setup, generate a self-signed certificate outside Git. Skip generation and Secret creation if the matching pair and Secret already exist. Keep the private key local.

```bash
mkdir -p "$HOME/wisecow-certs"
(
  cd "$HOME/wisecow-certs" || exit 1
  MSYS_NO_PATHCONV=1 openssl req -x509 -noenc -newkey rsa:2048 -keyout tls.key -out tls.crt -days 365 -subj "/CN=wisecow.local" -addext "subjectAltName=DNS:wisecow.local" &&
  kubectl create secret tls wisecow-tls --cert=tls.crt --key=tls.key -n default
)
kubectl apply -f k8s/ingress.yaml
kubectl describe ingress wisecow
kubectl port-forward -n traefik service/traefik 8443:443
```

Leave forwarding active. In another Git Bash window, test the hostname and certificate without changing system trust.

```bash
curl.exe -i --cacert "$(cygpath -w "$HOME/wisecow-certs/tls.crt")" --resolve wisecow.local:8443:127.0.0.1 https://wisecow.local:8443/
```

Expect HTTP 200 and a cow. Browsers may warn about the self-signed certificate. The local Ingress uses the manually created TLS Secret. Applying the whole directory can also overwrite the selected image.

## Monitoring

### Linux setup and automated tests

From the repository root, use Python 3.13 with venv support. The tests start a temporary HTTP server on loopback and exercise success, HTTP errors, timeouts, invalid arguments, logging and process limits. GitHub Actions runs these checks before building the container.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r scripts/requirements.txt
python -m unittest discover -s tests -v
python scripts/system_health_monitor.py --disk / --threshold 80 --max-processes 1000
```

For the HTTP checker on Linux, forward the application Service with `kubectl port-forward service/wisecow 9090:80` in a second terminal. Run `python scripts/application_health_checker.py --url http://127.0.0.1:9090 --timeout 5` in the activated environment. This checks application HTTP directly. The Traefik test above covers HTTPS. Use URLs without credentials or sensitive query parameters because the checker logs the URL.

### Windows Git Bash

Run these one-shot checks from the project root. For Python to resolve the local hostname, add `127.0.0.1 wisecow.local` to the Windows hosts file and keep the port forward running.

```bash
py -m venv .venv
source .venv/Scripts/activate
python -m pip install -r scripts/requirements.txt
python scripts/system_health_monitor.py --threshold 80
echo $?
python scripts/application_health_checker.py --url https://wisecow.local:8443 --cert "$(cygpath -w "$HOME/wisecow-certs/tls.crt")"
echo $?
```

The host monitor checks CPU, memory and the home drive by default. It warns when the process count exceeds 1000. Override this with `--max-processes`. The application checker accepts HTTP 2xx responses and measures elapsed time. Logs append to `system_health.log` and `application_health.log` in the working directory.

| Exit | Host monitor | Application checker |
|---|---|---|
| 0 | Within threshold | HTTP 2xx |
| 1 | Threshold exceeded | Unhealthy response or connectivity failure |
| 2 | Invalid input or collection error | Invalid input or checker error |

## Observed results

| Check | Result |
|---|---|
| Pod deletion | Replacement ready at age 3 seconds. Pod IP changed from 10.244.0.4 to 10.244.0.5 while Service IP remained 10.109.231.29. |
| Manual rollout using GHCR latest | New ReplicaSet ready with one Pod, previous ReplicaSet scaled to zero. |
| HTTPS | curl validated wisecow.local with the supplied certificate and received HTTP 200. |
| Python application check | HTTP 200 in 110.03 ms. A refused connection returned exit 1. Invalid URL and negative timeout returned exit 2. |
| Python host check | Thresholds of 100, 10 and 150 returned exits 0, 1 and 2 respectively. |

## Troubleshooting

- **Connection refused on 8443** — check the Traefik Pod and restart port forwarding.
- **Registry unauthorized** — confirm package access or use the local build path.
- **No backend** — check `kubectl get endpointslices -l kubernetes.io/service-name=wisecow` for a ready endpoint on port 4499.
- **Container exits on Windows checkout** — the Dockerfile removes carriage returns and installs the fortune database.

Stop forwarding with Ctrl+C. Run `minikube stop` when finished with the entire local cluster.

## Deployment and Testing Evidence

The following screenshots demonstrate the implementation,
deployment and verification of the Wisecow application.

<details>
<summary><b>01. Docker Image Build</b></summary>

### Docker Containerization

The application was containerized using a Debian-based
Docker image with the required runtime dependencies
and a non-root execution user.

![Docker Build](screenshots/01-docker-build.png)

</details>

<details>
<summary><b>02. GitHub Actions CI Pipeline</b></summary>

### Continuous Integration

GitHub Actions automatically builds the Docker image
and publishes it to GitHub Container Registry on
pushes to the main branch.

![GitHub Actions](screenshots/02-github-actions.png)

</details>

<details>
<summary><b>03. Kubernetes Deployment</b></summary>

### Container Orchestration

The application was deployed on Minikube using
Kubernetes Deployments, ReplicaSets and a ClusterIP Service.

![Kubernetes Deployment](screenshots/03-kubernetes-deployment.png)

</details>

<details>
<summary><b>04. Traefik Ingress Configuration</b></summary>

### Ingress and Traffic Routing

Traefik was installed using Helm to manage hostname-based
routing and TLS termination.

![Traefik Ingress](screenshots/04-traefik-ingress.png)

</details>

<details>
<summary><b>05. HTTPS and TLS Verification</b></summary>

### Secure Communication

HTTPS connectivity was verified using curl with
an explicitly trusted self-signed certificate.

Certificate hostname validation succeeded, and the
application returned HTTP 200 OK.

![HTTPS Verification](screenshots/05-https-verification.png)

</details>

<details>
<summary><b>06. Wisecow Application Output</b></summary>

### Application Functionality

The application generates random fortunes using
fortune and renders them using cowsay.

![Wisecow Application](screenshots/06-wisecow-application.png)

</details>

<details>
<summary><b>07. Python Monitoring and Health Checks</b></summary>

### Monitoring and Automation

Python scripts were developed to monitor system
resources and application availability, with
configurable thresholds, exception handling,
response time measurement and timestamped logging.

![Python Monitoring](screenshots/07-python-monitoring.png)

</details>

---

## Author

**Methesh Prakash Shetty**

- [GitHub](https://github.com/Methx17)
- [LinkedIn](https://www.linkedin.com/in/methesh-shetty/)

## Acknowledgements

Original application:
[Wisecow by nyrahul](https://github.com/nyrahul/wisecow)

Containerization, Kubernetes deployment, CI automation,
TLS configuration and monitoring scripts were implemented
as part of the AccuKnox DevOps assessment.
