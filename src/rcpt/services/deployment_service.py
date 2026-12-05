from rcpt.core.validators.network_validator import NetworkValidator
from rcpt.services.ssh_service import SSHService
from rcpt.services.template_engine import TemplateEngine
from rcpt.services.template_service import TemplateService


class DeploymentService:
    """High-level orchestration service for previewing, validating, and deploying router configs."""

    @staticmethod
    def preview_configuration(hostname: str, ip_address: str, vendor: str, context: dict | None = None) -> str:
        if context:
            return TemplateService.render_config(vendor, context)
        return TemplateEngine.render_config(hostname, ip_address, vendor)

    @staticmethod
    def deploy_to_device(
        hostname: str,
        ip_address: str,
        vendor: str,
        username: str = "admin",
        password: str = "admin",
        port: int = 22,
        context: dict | None = None,
        template_type: str = "interface",
    ) -> dict:
        if context:
            valid, errors = NetworkValidator.validate_deployment_context(context)
            if not valid:
                return {"success": False, "log": "[VALIDATION FAILED]\n" + "\n".join(errors)}
            config_text = TemplateService.render_config(vendor, context, template_type=template_type)
        else:
            config_text = TemplateEngine.render_config(hostname, ip_address, vendor)

        success, log, rollback_triggered, _ = SSHService.execute_with_rollback(
            host=ip_address,
            port=port,
            username=username,
            password=password,
            config_commands=config_text,
            vendor=vendor,
            hostname=hostname,
        )
        return {"success": success, "log": log, "rollback_triggered": rollback_triggered}

    @staticmethod
    def deploy_to_virtual_lab(hostname: str, ip_address: str, vendor: str) -> dict:
        return DeploymentService.deploy_to_device(
            hostname=hostname,
            ip_address=ip_address,
            vendor=vendor,
        )