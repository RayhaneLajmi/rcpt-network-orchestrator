import re


class RollbackService:
    FAILURE_PATTERNS = {
        "cisco_ios": [r"% Invalid input", r"% Unknown command", r"% Ambiguous command", r"% Incomplete command", r"% Failed"],
        "juniper_junos": [r"syntax error", r"commit failed", r"\berror:", r"unknown command"],
        "arista_eos": [r"% Invalid input", r"% Error", r"% Failed"],
        "mikrotik_ros": [r"bad command", r"syntax error", r"\bfailure:", r"expected end of command"],
        "frr": [r"% Unknown command", r"% Command incomplete", r"syntax error", r"\berror:"],
    }

    @staticmethod
    def detect_execution_failure(output: str, vendor: str) -> tuple[bool, str]:
        patterns = RollbackService.FAILURE_PATTERNS.get(
            (vendor or "").lower(), RollbackService.FAILURE_PATTERNS["cisco_ios"]
        )
        for pattern in patterns:
            if re.search(pattern, output or "", re.IGNORECASE):
                return True, f"Detected vendor CLI error pattern matching '{pattern}' in output."
        return False, ""

    @staticmethod
    def generate_rollback_commands(vendor: str, snapshot_config: str, failed_commands: str = "") -> str:
        v = (vendor or "").strip().lower()
        if v in ("juniper_junos", "juniper", "junos"):
            return "rollback 1\ncommit and-quit\n"

        if v in ("mikrotik_ros", "mikrotik", "routeros"):
            undo_lines = []
            for line in (failed_commands or "").splitlines():
                stripped = line.strip()
                if stripped.startswith("/interface vlan add "):
                    match = re.search(r'name="?([^"\s]+)"?', stripped)
                    if match:
                        undo_lines.append(f'/interface vlan remove [find name="{match.group(1)}"]')
                elif stripped.startswith("/ip address add "):
                    match = re.search(r"address=([^\s]+)", stripped)
                    if match:
                        undo_lines.append(f"/ip address remove [find address={match.group(1)}]")
            return "\n".join(undo_lines) if undo_lines else "/system history undo"

        if v in ("frr", "frrouting"):
            negations = []
            current_iface = None
            for line in (failed_commands or "").splitlines():
                stripped = line.strip()
                if stripped.lower().startswith("interface "):
                    current_iface = stripped
                elif stripped.lower().startswith("ip address ") and current_iface:
                    negations.append(current_iface)
                    negations.append(f" no {stripped}")
                    negations.append(" exit")
            return "\n".join(negations) if negations else "end"

        # Cisco IOS / Arista EOS: negate failed candidate commands, then restore snapshot
        negations = []
        current_iface = None
        for line in (failed_commands or "").splitlines():
            stripped = line.strip()
            if stripped.lower().startswith("interface "):
                current_iface = stripped
            elif stripped.lower().startswith("ip address ") and current_iface:
                negations.extend([current_iface, f" no {stripped}", " shutdown", " exit"])
            elif stripped.lower().startswith("vlan "):
                negations.append(f"no {stripped}")

        rollback_script = ["configure terminal", "! --- AUTOMATED ROLLBACK PAYLOAD ---"]
        rollback_script.extend(negations)
        if snapshot_config and snapshot_config.strip():
            rollback_script.append(snapshot_config.strip())
        rollback_script.append("end")
        return "\n".join(rollback_script)

    @staticmethod
    def verify_applied_state(post_config: str, candidate_config: str) -> tuple[bool, list[str]]:
        """Checks that key configured tokens (IP addresses, VLAN IDs, interfaces) exist in post-deployment running config."""
        missing = []
        post_lower = (post_config or "").lower()
        for line in (candidate_config or "").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("!") or stripped in ("end", "configure terminal"):
                continue
            if stripped.lower().startswith(("ip address ", "interface ", "vlan ")):
                if stripped.lower() not in post_lower:
                    missing.append(stripped)
        return len(missing) == 0, missing