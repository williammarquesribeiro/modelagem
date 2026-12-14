"""Catálogo local de referências de segurança usado para validar a análise do agente (E05).

O agente só pode citar o que está aqui: o esquema da resposta usa estes IDs como lista fechada e o backend confere
de novo. Item com ID fora do catálogo é descartado e contado. Isso impede técnica ou risco inventado no laudo.

É uma seleção, não o catálogo inteiro do MITRE ATT&CK: as técnicas mais comuns em aplicações web, APIs, sistemas
financeiros e identidade. Para aceitar outra técnica, acrescente o ID e o nome oficial abaixo (attack.mitre.org).
"""
from typing import Dict

STRIDE = (
    "Spoofing",
    "Tampering",
    "Repudiation",
    "Information Disclosure",
    "Denial of Service",
    "Elevation of Privilege",
)

# OWASP Top 10 (2021)
OWASP: Dict[str, str] = {
    "A01:2021": "Broken Access Control",
    "A02:2021": "Cryptographic Failures",
    "A03:2021": "Injection",
    "A04:2021": "Insecure Design",
    "A05:2021": "Security Misconfiguration",
    "A06:2021": "Vulnerable and Outdated Components",
    "A07:2021": "Identification and Authentication Failures",
    "A08:2021": "Software and Data Integrity Failures",
    "A09:2021": "Security Logging and Monitoring Failures",
    "A10:2021": "Server-Side Request Forgery (SSRF)",
}

# MITRE ATT&CK Enterprise: táticas
TATICAS: Dict[str, str] = {
    "TA0043": "Reconnaissance",
    "TA0042": "Resource Development",
    "TA0001": "Initial Access",
    "TA0002": "Execution",
    "TA0003": "Persistence",
    "TA0004": "Privilege Escalation",
    "TA0005": "Defense Evasion",
    "TA0006": "Credential Access",
    "TA0007": "Discovery",
    "TA0008": "Lateral Movement",
    "TA0009": "Collection",
    "TA0011": "Command and Control",
    "TA0010": "Exfiltration",
    "TA0040": "Impact",
}

# MITRE ATT&CK Enterprise: técnicas selecionadas
TECNICAS: Dict[str, str] = {
    "T1595": "Active Scanning",
    "T1589": "Gather Victim Identity Information",
    "T1190": "Exploit Public-Facing Application",
    "T1133": "External Remote Services",
    "T1078": "Valid Accounts",
    "T1199": "Trusted Relationship",
    "T1195": "Supply Chain Compromise",
    "T1195.002": "Compromise Software Supply Chain",
    "T1566": "Phishing",
    "T1059": "Command and Scripting Interpreter",
    "T1203": "Exploitation for Client Execution",
    "T1505.003": "Server Software Component: Web Shell",
    "T1098": "Account Manipulation",
    "T1136": "Create Account",
    "T1068": "Exploitation for Privilege Escalation",
    "T1548": "Abuse Elevation Control Mechanism",
    "T1562": "Impair Defenses",
    "T1070": "Indicator Removal",
    "T1110": "Brute Force",
    "T1110.001": "Brute Force: Password Guessing",
    "T1110.003": "Brute Force: Password Spraying",
    "T1110.004": "Brute Force: Credential Stuffing",
    "T1528": "Steal Application Access Token",
    "T1539": "Steal Web Session Cookie",
    "T1550.001": "Use Alternate Authentication Material: Application Access Token",
    "T1552": "Unsecured Credentials",
    "T1555": "Credentials from Password Stores",
    "T1556": "Modify Authentication Process",
    "T1557": "Adversary-in-the-Middle",
    "T1606": "Forge Web Credentials",
    "T1111": "Multi-Factor Authentication Interception",
    "T1621": "Multi-Factor Authentication Request Generation",
    "T1056": "Input Capture",
    "T1040": "Network Sniffing",
    "T1087": "Account Discovery",
    "T1046": "Network Service Discovery",
    "T1210": "Exploitation of Remote Services",
    "T1005": "Data from Local System",
    "T1213": "Data from Information Repositories",
    "T1530": "Data from Cloud Storage",
    "T1119": "Automated Collection",
    "T1071": "Application Layer Protocol",
    "T1041": "Exfiltration Over C2 Channel",
    "T1048": "Exfiltration Over Alternative Protocol",
    "T1567": "Exfiltration Over Web Service",
    "T1485": "Data Destruction",
    "T1486": "Data Encrypted for Impact",
    "T1489": "Service Stop",
    "T1498": "Network Denial of Service",
    "T1499": "Endpoint Denial of Service",
    "T1531": "Account Access Removal",
    "T1565": "Data Manipulation",
    "T1565.001": "Data Manipulation: Stored Data Manipulation",
    "T1565.002": "Data Manipulation: Transmitted Data Manipulation",
    "T1657": "Financial Theft",
}

PASTA = (
    "1-Define Objectives",
    "2-Define Technical Scope",
    "3-Application Decomposition",
    "4-Threat Analysis",
    "5-Vulnerability Analysis",
    "6-Attack Modeling",
    "7-Risk & Impact Analysis",
)

NIVEIS = ("Low", "Medium", "High", "Critical")
ORDEM_NIVEL = {n: i for i, n in enumerate(NIVEIS)}


def owasp_rotulo(owasp_id: str) -> str:
    return f"{owasp_id} - {OWASP[owasp_id]}"


def tecnica_rotulo(tecnica_id: str) -> str:
    return f"{TECNICAS[tecnica_id]} ({tecnica_id})"


def tatica_por_nome(nome: str) -> str:
    """ID da tática a partir do nome (usado para comparar com o que as regras produzem)."""
    return next((i for i, n in TATICAS.items() if n.lower() == (nome or "").strip().lower()), "")
