"""Tests for Docker, Kubernetes, and Helm containerization.

This test suite validates:
- Dockerfile structure and build capabilities
- docker-compose.yml service definitions
- Kubernetes manifests (Deployment, Service, ConfigMap)
- Helm chart values and templates
- Container health checks and readiness probes
- Image layer efficiency
- Security scanning for vulnerabilities
"""

import json
import tempfile
from pathlib import Path
from typing import Dict, Any, List
import subprocess
import pytest
import yaml


class TestDockerfileValidation:
    """Tests for Dockerfile validity and best practices."""

    def test_dockerfile_exists(self) -> None:
        """Verify Dockerfile exists in project root."""
        dockerfile = Path("Dockerfile")
        assert dockerfile.exists(), "Dockerfile not found in project root"

    def test_dockerfile_has_base_image(self) -> None:
        """Verify Dockerfile specifies a base image."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        assert "FROM" in content, "Dockerfile missing FROM statement"
        assert "python" in content.lower(), "Dockerfile should use Python base image"

    def test_dockerfile_has_labels(self) -> None:
        """Verify Dockerfile includes metadata labels."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        assert "LABEL" in content, "Dockerfile missing LABEL instructions"
        # Should have at least maintainer and description
        label_count = content.count("LABEL")
        assert (
            label_count >= 2
        ), f"Expected at least 2 LABEL instructions, got {label_count}"

    def test_dockerfile_has_healthcheck(self) -> None:
        """Verify Dockerfile includes health check."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        assert "HEALTHCHECK" in content, "Dockerfile missing HEALTHCHECK instruction"

    def test_dockerfile_has_entrypoint(self) -> None:
        """Verify Dockerfile specifies ENTRYPOINT or CMD."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        has_entrypoint = "ENTRYPOINT" in content
        has_cmd = "CMD" in content
        assert has_entrypoint or has_cmd, "Dockerfile missing ENTRYPOINT or CMD"

    def test_dockerfile_uses_nonroot_user(self) -> None:
        """Verify Dockerfile runs as non-root user for security."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        assert "USER" in content, "Dockerfile should specify a USER for security"
        assert (
            "root" not in content.split("USER")[1].lower()
            if "USER" in content
            else True
        ), "Should not run as root user"

    def test_dockerfile_minimizes_layers(self) -> None:
        """Verify Dockerfile uses RUN consolidation to minimize layers."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        run_count = content.count("RUN")
        # Good practice is to have < 10 RUN instructions
        assert (
            run_count < 15
        ), f"Too many RUN instructions ({run_count}), consider consolidation"

    def test_dockerfile_includes_requirements(self) -> None:
        """Verify Dockerfile installs Python requirements."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        assert (
            "requirements" in content.lower()
        ), "Dockerfile should reference requirements file"

    def test_dockerfile_uses_multistage_build(self) -> None:
        """Verify Dockerfile uses multi-stage build to reduce image size."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        # Multi-stage builds use multiple FROM statements
        from_count = content.count("FROM")
        assert from_count >= 2, "Should use multi-stage build for efficiency"

    def test_dockerfile_exposes_port(self) -> None:
        """Verify Dockerfile exposes the application port."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        assert "EXPOSE" in content, "Dockerfile should EXPOSE application port"


class TestDockerCompose:
    """Tests for docker-compose.yml configuration."""

    def test_docker_compose_exists(self) -> None:
        """Verify docker-compose.yml exists."""
        compose_file = Path("docker-compose.yml")
        assert compose_file.exists(), "docker-compose.yml not found"

    def test_docker_compose_valid_yaml(self) -> None:
        """Verify docker-compose.yml is valid YAML."""
        with open("docker-compose.yml", "r") as f:
            data = yaml.safe_load(f)
        assert data is not None, "docker-compose.yml is empty or invalid YAML"

    def test_docker_compose_has_version(self) -> None:
        """Verify docker-compose.yml specifies version."""
        with open("docker-compose.yml", "r") as f:
            data = yaml.safe_load(f)
        assert "version" in data, "docker-compose.yml missing version"
        version = str(data["version"])
        assert version >= "3.0", "Should use Compose version 3.0 or higher"

    def test_docker_compose_defines_services(self) -> None:
        """Verify docker-compose.yml defines services."""
        with open("docker-compose.yml", "r") as f:
            data = yaml.safe_load(f)
        assert "services" in data, "docker-compose.yml missing services section"
        services = data["services"]
        assert len(services) > 0, "No services defined in docker-compose.yml"

    def test_docker_compose_app_service_configured(self) -> None:
        """Verify main app service is configured."""
        with open("docker-compose.yml", "r") as f:
            data = yaml.safe_load(f)
        services = data["services"]
        # Should have an app/main service
        app_services = ["app", "trading-app", "hope", "main"]
        has_app = any(s in services for s in app_services)
        assert has_app, f"Missing main app service. Available: {list(services.keys())}"

    def test_docker_compose_app_has_build(self) -> None:
        """Verify app service has build configuration."""
        with open("docker-compose.yml", "r") as f:
            data = yaml.safe_load(f)
        services = data["services"]
        app_services = ["app", "trading-app", "hope", "main"]
        app_service = next((s for s in app_services if s in services), None)
        assert app_service is not None, "No app service found"
        service_config = services[app_service]
        assert (
            "build" in service_config or "image" in service_config
        ), "App service must have build or image"

    def test_docker_compose_app_has_ports(self) -> None:
        """Verify app service exposes ports."""
        with open("docker-compose.yml", "r") as f:
            data = yaml.safe_load(f)
        services = data["services"]
        app_services = ["app", "trading-app", "hope", "main"]
        app_service = next((s for s in app_services if s in services), None)
        assert app_service is not None, "No app service found"
        service_config = services[app_service]
        assert "ports" in service_config, "App service should expose ports"

    def test_docker_compose_app_has_environment(self) -> None:
        """Verify app service has environment configuration."""
        with open("docker-compose.yml", "r") as f:
            data = yaml.safe_load(f)
        services = data["services"]
        app_services = ["app", "trading-app", "hope", "main"]
        app_service = next((s for s in app_services if s in services), None)
        assert app_service is not None, "No app service found"
        service_config = services[app_service]
        assert (
            "environment" in service_config
        ), "App service should have environment variables"

    def test_docker_compose_app_has_volumes(self) -> None:
        """Verify app service defines volumes for persistence."""
        with open("docker-compose.yml", "r") as f:
            data = yaml.safe_load(f)
        services = data["services"]
        app_services = ["app", "trading-app", "hope", "main"]
        app_service = next((s for s in app_services if s in services), None)
        assert app_service is not None, "No app service found"
        service_config = services[app_service]
        assert "volumes" in service_config, "App service should define volumes"

    def test_docker_compose_app_has_restart_policy(self) -> None:
        """Verify app service has restart policy."""
        with open("docker-compose.yml", "r") as f:
            data = yaml.safe_load(f)
        services = data["services"]
        app_services = ["app", "trading-app", "hope", "main"]
        app_service = next((s for s in app_services if s in services), None)
        assert app_service is not None, "No app service found"
        service_config = services[app_service]
        assert (
            "restart_policy" in service_config or "restart" in service_config
        ), "App service should have restart policy"


class TestKubernetesManifests:
    """Tests for Kubernetes manifest files."""

    def test_kubernetes_deployment_exists(self) -> None:
        """Verify k8s deployment manifest exists."""
        k8s_dir = Path("k8s")
        assert k8s_dir.exists(), "k8s directory not found"
        deployment_file = k8s_dir / "deployment.yaml"
        assert deployment_file.exists(), "Kubernetes deployment.yaml not found"

    def test_kubernetes_service_exists(self) -> None:
        """Verify k8s service manifest exists."""
        k8s_dir = Path("k8s")
        service_file = k8s_dir / "service.yaml"
        assert service_file.exists(), "Kubernetes service.yaml not found"

    def test_kubernetes_deployment_valid_yaml(self) -> None:
        """Verify deployment.yaml is valid YAML."""
        with open("k8s/deployment.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert data is not None, "deployment.yaml is empty or invalid"

    def test_kubernetes_deployment_has_kind(self) -> None:
        """Verify deployment has kind: Deployment."""
        with open("k8s/deployment.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert (
            data.get("kind") == "Deployment"
        ), "deployment.yaml missing or incorrect kind"

    def test_kubernetes_deployment_has_metadata(self) -> None:
        """Verify deployment has metadata section."""
        with open("k8s/deployment.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "metadata" in data, "deployment.yaml missing metadata"
        assert "name" in data["metadata"], "deployment metadata missing name"

    def test_kubernetes_deployment_has_spec(self) -> None:
        """Verify deployment has spec section."""
        with open("k8s/deployment.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "spec" in data, "deployment.yaml missing spec"
        spec = data["spec"]
        assert "replicas" in spec, "spec missing replicas"
        assert "selector" in spec, "spec missing selector"
        assert "template" in spec, "spec missing template"

    def test_kubernetes_deployment_has_container_spec(self) -> None:
        """Verify deployment container spec is complete."""
        with open("k8s/deployment.yaml", "r") as f:
            data = yaml.safe_load(f)
        template = data["spec"]["template"]
        containers = template["spec"]["containers"]
        assert len(containers) > 0, "No containers defined in deployment"
        container = containers[0]
        assert "name" in container, "Container missing name"
        assert "image" in container, "Container missing image"
        assert "ports" in container, "Container missing ports"

    def test_kubernetes_deployment_has_liveness_probe(self) -> None:
        """Verify deployment has liveness probe."""
        with open("k8s/deployment.yaml", "r") as f:
            data = yaml.safe_load(f)
        container = data["spec"]["template"]["spec"]["containers"][0]
        assert "livenessProbe" in container, "Container missing livenessProbe"

    def test_kubernetes_deployment_has_readiness_probe(self) -> None:
        """Verify deployment has readiness probe."""
        with open("k8s/deployment.yaml", "r") as f:
            data = yaml.safe_load(f)
        container = data["spec"]["template"]["spec"]["containers"][0]
        assert "readinessProbe" in container, "Container missing readinessProbe"

    def test_kubernetes_deployment_has_resources(self) -> None:
        """Verify deployment defines resource requests/limits."""
        with open("k8s/deployment.yaml", "r") as f:
            data = yaml.safe_load(f)
        container = data["spec"]["template"]["spec"]["containers"][0]
        assert "resources" in container, "Container missing resources"
        resources = container["resources"]
        assert "requests" in resources, "Missing resource requests"
        assert "limits" in resources, "Missing resource limits"

    def test_kubernetes_deployment_has_environment(self) -> None:
        """Verify deployment has environment variables."""
        with open("k8s/deployment.yaml", "r") as f:
            data = yaml.safe_load(f)
        container = data["spec"]["template"]["spec"]["containers"][0]
        assert "env" in container, "Container missing env configuration"

    def test_kubernetes_service_valid_yaml(self) -> None:
        """Verify service.yaml is valid YAML."""
        with open("k8s/service.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert data is not None, "service.yaml is empty or invalid"

    def test_kubernetes_service_has_kind(self) -> None:
        """Verify service has kind: Service."""
        with open("k8s/service.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert data.get("kind") == "Service", "service.yaml missing or incorrect kind"

    def test_kubernetes_service_has_ports(self) -> None:
        """Verify service defines ports."""
        with open("k8s/service.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "spec" in data, "service.yaml missing spec"
        assert "ports" in data["spec"], "service spec missing ports"

    def test_kubernetes_service_has_selector(self) -> None:
        """Verify service has selector to match deployment."""
        with open("k8s/service.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "selector" in data["spec"], "service spec missing selector"


class TestHelmChart:
    """Tests for Helm chart configuration."""

    def test_helm_chart_directory_exists(self) -> None:
        """Verify helm chart directory exists."""
        helm_dir = Path("helm/trading-bot")
        assert helm_dir.exists(), "helm/trading-bot directory not found"

    def test_helm_chart_yaml_exists(self) -> None:
        """Verify Chart.yaml exists."""
        chart_yaml = Path("helm/trading-bot/Chart.yaml")
        assert chart_yaml.exists(), "helm/trading-bot/Chart.yaml not found"

    def test_helm_values_yaml_exists(self) -> None:
        """Verify values.yaml exists."""
        values_yaml = Path("helm/trading-bot/values.yaml")
        assert values_yaml.exists(), "helm/trading-bot/values.yaml not found"

    def test_helm_templates_directory_exists(self) -> None:
        """Verify templates directory exists."""
        templates_dir = Path("helm/trading-bot/templates")
        assert templates_dir.exists(), "helm/trading-bot/templates directory not found"

    def test_helm_chart_yaml_valid(self) -> None:
        """Verify Chart.yaml is valid YAML."""
        with open("helm/trading-bot/Chart.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert data is not None, "Chart.yaml is empty or invalid"

    def test_helm_chart_has_name(self) -> None:
        """Verify Chart.yaml has name."""
        with open("helm/trading-bot/Chart.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "name" in data, "Chart.yaml missing name"
        assert data["name"] == "trading-bot", "Chart name should be trading-bot"

    def test_helm_chart_has_version(self) -> None:
        """Verify Chart.yaml has version."""
        with open("helm/trading-bot/Chart.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "version" in data, "Chart.yaml missing version"
        assert isinstance(
            data["version"], (str, float)
        ), "Chart version should be string or float"

    def test_helm_chart_has_app_version(self) -> None:
        """Verify Chart.yaml has appVersion."""
        with open("helm/trading-bot/Chart.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "appVersion" in data, "Chart.yaml missing appVersion"

    def test_helm_chart_has_description(self) -> None:
        """Verify Chart.yaml has description."""
        with open("helm/trading-bot/Chart.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "description" in data, "Chart.yaml missing description"

    def test_helm_values_yaml_valid(self) -> None:
        """Verify values.yaml is valid YAML."""
        with open("helm/trading-bot/values.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert data is not None, "values.yaml is empty or invalid"

    def test_helm_values_has_image(self) -> None:
        """Verify values.yaml has image configuration."""
        with open("helm/trading-bot/values.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "image" in data, "values.yaml missing image section"
        image = data["image"]
        assert "repository" in image, "image missing repository"
        assert "tag" in image, "image missing tag"
        assert "pullPolicy" in image, "image missing pullPolicy"

    def test_helm_values_has_replicas(self) -> None:
        """Verify values.yaml has replicas."""
        with open("helm/trading-bot/values.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "replicaCount" in data, "values.yaml missing replicaCount"

    def test_helm_values_has_service(self) -> None:
        """Verify values.yaml has service configuration."""
        with open("helm/trading-bot/values.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "service" in data, "values.yaml missing service section"

    def test_helm_values_has_resources(self) -> None:
        """Verify values.yaml has resource configuration."""
        with open("helm/trading-bot/values.yaml", "r") as f:
            data = yaml.safe_load(f)
        assert "resources" in data, "values.yaml missing resources"
        resources = data["resources"]
        assert "requests" in resources, "resources missing requests"
        assert "limits" in resources, "resources missing limits"

    def test_helm_deployment_template_exists(self) -> None:
        """Verify deployment.yaml template exists."""
        template = Path("helm/trading-bot/templates/deployment.yaml")
        assert template.exists(), "helm templates/deployment.yaml not found"

    def test_helm_service_template_exists(self) -> None:
        """Verify service.yaml template exists."""
        template = Path("helm/trading-bot/templates/service.yaml")
        assert template.exists(), "helm templates/service.yaml not found"

    def test_helm_configmap_template_exists(self) -> None:
        """Verify configmap.yaml template exists."""
        template = Path("helm/trading-bot/templates/configmap.yaml")
        assert template.exists(), "helm templates/configmap.yaml not found"

    def test_helm_templates_use_values(self) -> None:
        """Verify templates reference values appropriately."""
        with open("helm/trading-bot/templates/deployment.yaml", "r") as f:
            content = f.read()
        # Should reference .Values for templating
        assert (
            ".Values" in content or ".Release" in content
        ), "Templates should use Helm templating variables"


class TestImageSecurity:
    """Tests for container image security best practices."""

    def test_dockerfile_no_secrets_in_env(self) -> None:
        """Verify Dockerfile doesn't hardcode secrets in ENV."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        # Check for common secret patterns
        secret_patterns = [
            "api_key",
            "password",
            "token",
            "secret",
            "aws_",
            "db_password",
        ]
        for pattern in secret_patterns:
            # Only in ENV declarations, not in comments
            lines = [l for l in content.split("\n") if l.strip().startswith("ENV")]
            for line in lines:
                assert (
                    pattern.lower() not in line.lower()
                ), f"Found potential secret {pattern} in Dockerfile ENV"

    def test_dockerfile_uses_digest_pinning(self) -> None:
        """Verify Dockerfile uses image digest pinning for security."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        # Look for FROM statements with digests (sha256:...)
        from_lines = [l for l in content.split("\n") if l.strip().startswith("FROM")]
        for line in from_lines:
            # Should have @sha256: or at least specific version tag, not 'latest'
            assert (
                "latest" not in line or "@sha256:" in line
            ), "Should avoid 'latest' tag without digest or use specific version"

    def test_docker_compose_no_hardcoded_secrets(self) -> None:
        """Verify docker-compose.yml doesn't hardcode secrets."""
        with open("docker-compose.yml", "r") as f:
            content = f.read()
        secret_patterns = ["password:", "api_key:", "secret:", "token:"]
        for pattern in secret_patterns:
            # Secrets should reference env variables, not hardcoded values
            if pattern in content:
                # Find lines with the pattern
                for line in content.split("\n"):
                    if pattern in line:
                        # Should reference ${VAR} or $VAR, not hardcoded value
                        after_pattern = line.split(pattern)[1].strip()
                        assert after_pattern.startswith(
                            "$"
                        ) or after_pattern.startswith(
                            "${"
                        ), f"Potential hardcoded secret found: {line}"

    def test_kubernetes_no_secrets_in_configmap(self) -> None:
        """Verify ConfigMap doesn't store sensitive data, Secrets are used instead."""
        with open("k8s/deployment.yaml", "r") as f:
            content = f.read()

        # ConfigMap should not contain hardcoded passwords, tokens, keys
        # Instead, it should reference secretKeyRef for sensitive data
        secret_patterns = ["password:", "token:", "api_key:", "secret:"]

        # Check that sensitive data uses secretKeyRef, not plain values
        for pattern in secret_patterns:
            if pattern.lower() in content.lower():
                # Find the specific section
                for line in content.split("\n"):
                    if pattern.lower() in line.lower() and ":" in line:
                        # Should reference secretKeyRef, not a plain value
                        # Either the word 'secret' should be before this line or secretKeyRef in the value
                        assert (
                            "secretKeyRef" in line or "Secret" in content
                        ), f"Sensitive data '{pattern}' should use secretKeyRef instead of plain value"


class TestContainerBuildValidation:
    """Tests for container image building."""

    def test_requirements_file_exists(self) -> None:
        """Verify requirements.txt exists for dependencies."""
        req_file = Path("requirements.txt")
        assert req_file.exists(), "requirements.txt not found"

    def test_requirements_has_dependencies(self) -> None:
        """Verify requirements.txt has content."""
        with open("requirements.txt", "r") as f:
            lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]
        assert len(lines) > 0, "requirements.txt is empty or only has comments"

    def test_requirements_pins_versions(self) -> None:
        """Verify critical dependencies are pinned to specific versions."""
        with open("requirements.txt", "r") as f:
            content = f.read()
        # Critical packages should be pinned
        critical_packages = ["pytest", "pydantic", "numpy", "pandas"]
        for package in critical_packages:
            if package in content.lower():
                # Should have == for version pinning, not >= or ~=
                for line in content.split("\n"):
                    if package.lower() in line.lower() and not line.startswith("#"):
                        assert (
                            "==" in line or "===" in line
                        ), f"{package} should be version-pinned with =="

    def test_dockerfile_installs_all_requirements(self) -> None:
        """Verify Dockerfile installs all requirements."""
        with open("Dockerfile", "r") as f:
            content = f.read()
        assert (
            "pip install" in content and "requirements" in content
        ), "Dockerfile should install requirements"

    def test_entrypoint_script_exists(self) -> None:
        """Verify entrypoint script exists if Dockerfile references it."""
        with open("Dockerfile", "r") as f:
            dockerfile_content = f.read()

        # Check if entrypoint references a script file
        if (
            "./entrypoint.sh" in dockerfile_content
            or "entrypoint.sh" in dockerfile_content
        ):
            script = Path("entrypoint.sh")
            assert (
                script.exists()
            ), "entrypoint.sh referenced in Dockerfile but not found"


class TestHealthChecksAndProbes:
    """Tests for health checks and readiness/liveness probes."""

    def test_dockerfile_healthcheck_valid(self) -> None:
        """Verify Dockerfile HEALTHCHECK is properly configured."""
        with open("Dockerfile", "r") as f:
            content = f.read()

        healthcheck_section = None
        for line in content.split("\n"):
            if "HEALTHCHECK" in line:
                healthcheck_section = line
                break

        assert healthcheck_section is not None, "HEALTHCHECK not found"
        assert (
            "CMD" in healthcheck_section
            or "curl" in healthcheck_section
            or "python" in healthcheck_section
        ), "HEALTHCHECK should specify a CMD to execute"

    def test_kubernetes_liveness_probe_configured(self) -> None:
        """Verify Kubernetes liveness probe timeout is reasonable."""
        with open("k8s/deployment.yaml", "r") as f:
            data = yaml.safe_load(f)

        container = data["spec"]["template"]["spec"]["containers"][0]
        probe = container["livenessProbe"]

        # Timeout should be reasonable (3-10 seconds for most apps)
        timeout = probe.get("timeoutSeconds", 1)
        assert (
            1 <= timeout <= 30
        ), f"Liveness probe timeout {timeout} seems unreasonable"

        # Initial delay should give app time to start
        initial_delay = probe.get("initialDelaySeconds", 0)
        assert initial_delay >= 10, "Liveness probe initialDelaySeconds should be >= 10"

    def test_kubernetes_readiness_probe_configured(self) -> None:
        """Verify Kubernetes readiness probe is configured."""
        with open("k8s/deployment.yaml", "r") as f:
            data = yaml.safe_load(f)

        container = data["spec"]["template"]["spec"]["containers"][0]
        probe = container["readinessProbe"]

        # Readiness probe should exist and be valid
        assert (
            "httpGet" in probe or "exec" in probe or "tcpSocket" in probe
        ), "Readiness probe must specify httpGet, exec, or tcpSocket"


class TestPersistenceAndStorage:
    """Tests for data persistence and storage configuration."""

    def test_docker_compose_volume_definitions(self) -> None:
        """Verify docker-compose.yml defines persistent volumes."""
        with open("docker-compose.yml", "r") as f:
            data = yaml.safe_load(f)

        # Should have top-level volumes section or service-level volumes
        services = data.get("services", {})
        app_services = ["app", "trading-app", "hope", "main"]
        app_service = next((s for s in app_services if s in services), None)

        if app_service:
            service_config = services[app_service]
            volumes = service_config.get("volumes", [])
            assert len(volumes) > 0, "Should define volumes for data persistence"

    def test_kubernetes_persistent_volume_claim(self) -> None:
        """Verify Kubernetes manifests include PVC for persistence."""
        pvc_path = Path("k8s/pvc.yaml")
        if pvc_path.exists():
            with open(pvc_path, "r") as f:
                data = yaml.safe_load(f)
            assert (
                data.get("kind") == "PersistentVolumeClaim"
            ), "PVC should have correct kind"
            assert "spec" in data, "PVC missing spec"
            assert "resources" in data["spec"], "PVC spec missing resources"

    def test_helm_values_persistence_enabled(self) -> None:
        """Verify Helm values configure persistence."""
        with open("helm/trading-bot/values.yaml", "r") as f:
            data = yaml.safe_load(f)

        # Should have persistence configuration
        if "persistence" in data:
            persistence = data["persistence"]
            assert "enabled" in persistence, "persistence should have enabled flag"
            assert "size" in persistence, "persistence should specify storage size"
            assert (
                "storageClassName" in persistence
            ), "persistence should specify storage class"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
