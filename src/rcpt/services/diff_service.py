import difflib

class DiffService:
    @staticmethod
    def generate_unified_diff(running_config: str, candidate_config: str) -> str:
        """
        Generates a standard unified diff string comparing running vs candidate configurations.
        """
        running_lines = running_config.splitlines(keepends=True)
        candidate_lines = candidate_config.splitlines(keepends=True)

        diff_gen = difflib.unified_diff(
            running_lines,
            candidate_lines,
            fromfile='running_config',
            tofile='candidate_config',
            n=3
        )
        return "".join(diff_gen)

    @staticmethod
    def generate_html_diff(running_config: str, candidate_config: str) -> str:
        """
        Generates an HTML representation with green/red line highlighting for PySide6 QTextEdit.
        """
        running_lines = running_config.splitlines()
        candidate_lines = candidate_config.splitlines()

        matcher = difflib.SequenceMatcher(None, running_lines, candidate_lines)
        html_output = ["<pre style='font-family: Cascadia Code, monospace; font-size: 13px; color: #d4d4d4; background-color: #1e1e1e; margin: 0;'>"]

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == 'equal':
                for line in running_lines[i1:i2]:
                    html_output.append(f"  {line}")
            elif tag == 'replace':
                for line in running_lines[i1:i2]:
                    html_output.append(f"<span style='background-color: #5a1d1d; color: #f85149;'>- {line}</span>")
                for line in candidate_lines[j1:j2]:
                    html_output.append(f"<span style='background-color: #1e4620; color: #3fb950;'>+ {line}</span>")
            elif tag == 'delete':
                for line in running_lines[i1:i2]:
                    html_output.append(f"<span style='background-color: #5a1d1d; color: #f85149;'>- {line}</span>")
            elif tag == 'insert':
                for line in candidate_lines[j1:j2]:
                    html_output.append(f"<span style='background-color: #1e4620; color: #3fb950;'>+ {line}</span>")

        html_output.append("</pre>")
        return "\n".join(html_output)