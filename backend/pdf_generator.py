from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle
from reportlab.pdfgen import canvas
from io import BytesIO
from datetime import datetime

def generate_threat_report_pdf(project: dict) -> BytesIO:
    """Generate PDF report for threat analysis"""
    buffer = BytesIO()
    
    # Create PDF document
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2*cm,
        leftMargin=2*cm,
        topMargin=2*cm,
        bottomMargin=2*cm
    )
    
    # Styles
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        textColor=colors.HexColor('#1A1A1A'),
        spaceAfter=30,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold'
    )
    
    heading1_style = ParagraphStyle(
        'CustomHeading1',
        parent=styles['Heading1'],
        fontSize=16,
        textColor=colors.HexColor('#FF6B00'),
        spaceAfter=12,
        spaceBefore=12,
        fontName='Helvetica-Bold'
    )
    
    heading2_style = ParagraphStyle(
        'CustomHeading2',
        parent=styles['Heading2'],
        fontSize=14,
        textColor=colors.HexColor('#1A1A1A'),
        spaceAfter=10,
        spaceBefore=10,
        fontName='Helvetica-Bold'
    )
    
    normal_style = ParagraphStyle(
        'CustomNormal',
        parent=styles['Normal'],
        fontSize=10,
        textColor=colors.HexColor('#2D2D2D'),
        alignment=TA_JUSTIFY,
        spaceAfter=6
    )
    
    # Build document content
    story = []
    
    # Header
    story.append(Paragraph("Banco BMG", title_style))
    story.append(Paragraph("Relatório de Modelagem de Ameaças", heading1_style))
    story.append(Paragraph(f"Data: {datetime.now().strftime('%d/%m/%Y %H:%M')}", normal_style))
    story.append(Spacer(1, 0.5*cm))
    
    # Project Information
    story.append(Paragraph("1. INFORMAÇÕES DO PROJETO", heading1_style))
    story.append(Paragraph(f"<b>Nome:</b> {project['name']}", normal_style))
    story.append(Paragraph(f"<b>Descrição:</b> {project['description']}", normal_style))
    story.append(Spacer(1, 0.3*cm))
    
    # Scope
    story.append(Paragraph("<b>Escopo:</b>", heading2_style))
    if project['scope']['has_cash_flow']:
        story.append(Paragraph("• Fluxo de Entrada/Saída de Dinheiro (Cash-In/Out)", normal_style))
    if project['scope']['has_external_access']:
        story.append(Paragraph("• Aplicação com Acesso Externo (Web/API/Mobile)", normal_style))
    if project['scope']['has_auth_flow']:
        story.append(Paragraph("• Fluxo de Autenticação/Autorização", normal_style))
    
    story.append(Spacer(1, 0.3*cm))
    
    # Architecture Components
    if project.get('architecture_components'):
        story.append(Paragraph("<b>Componentes de Arquitetura:</b>", heading2_style))
        for comp in project['architecture_components']:
            story.append(Paragraph(f"• {comp}", normal_style))
        story.append(Spacer(1, 0.3*cm))
    
    # Integrations
    if project.get('integrations'):
        story.append(Paragraph("<b>Integrações Externas:</b>", heading2_style))
        for integ in project['integrations']:
            story.append(Paragraph(f"• {integ}", normal_style))
        story.append(Spacer(1, 0.3*cm))
    
    # Data Types
    if project.get('data_types'):
        story.append(Paragraph("<b>Tipos de Dados:</b>", heading2_style))
        for dt in project['data_types']:
            story.append(Paragraph(f"• {dt}", normal_style))
        story.append(Spacer(1, 0.3*cm))
    
    # Data Flow Diagram
    if project.get('data_flow_description'):
        story.append(Paragraph("<b>Diagrama de Fluxo de Dados (DFD):</b>", heading2_style))
        story.append(Paragraph(project['data_flow_description'], normal_style))
    
    story.append(PageBreak())
    
    # Analysis Results
    if project.get('analysis'):
        analysis = project['analysis']
        
        # Risk Score
        story.append(Paragraph("2. CLASSIFICAÇÃO DE RISCO", heading1_style))
        risk_color = get_risk_color(analysis.get('risk_score', 'Unknown'))
        story.append(Paragraph(
            f"<font color='{risk_color}'><b>Nível de Risco: {analysis.get('risk_score', 'Unknown')}</b></font>",
            heading2_style
        ))
        story.append(Paragraph(analysis.get('summary', ''), normal_style))
        story.append(Spacer(1, 0.5*cm))
        
        # Critical Assets
        if analysis.get('critical_assets'):
            story.append(Paragraph("3. ATIVOS CRÍTICOS", heading1_style))
            for asset in analysis['critical_assets']:
                story.append(Paragraph(f"• {asset}", normal_style))
            story.append(PageBreak())
        
        # Threat Vectors
        if analysis.get('threat_vectors'):
            story.append(Paragraph("4. VETORES DE AMEAÇA (STRIDE)", heading1_style))
            for threat in analysis['threat_vectors']:
                story.append(Paragraph(f"<b>{threat['category']}</b>", heading2_style))
                story.append(Paragraph(threat['description'], normal_style))
                story.append(Paragraph(
                    f"<b>Probabilidade:</b> {threat['likelihood']} | <b>Impacto:</b> {threat['impact']}",
                    normal_style
                ))
                story.append(Paragraph("<b>Componentes Afetados:</b>", normal_style))
                for comp in threat.get('affected_components', []):
                    story.append(Paragraph(f"  • {comp}", normal_style))
                story.append(Spacer(1, 0.3*cm))
            story.append(PageBreak())
        
        # OWASP Risks
        if analysis.get('owasp_risks'):
            story.append(Paragraph("5. RISCOS OWASP TOP 10", heading1_style))
            for risk in analysis['owasp_risks']:
                story.append(Paragraph(f"<b>{risk['risk_name']}</b> - {risk['severity']}", heading2_style))
                story.append(Paragraph(risk['description'], normal_style))
                story.append(Spacer(1, 0.3*cm))
            story.append(PageBreak())
        
        # MITRE ATT&CK
        if analysis.get('mitre_tactics'):
            story.append(Paragraph("6. TÁTICAS MITRE ATT&CK", heading1_style))
            for tactic in analysis['mitre_tactics']:
                story.append(Paragraph(f"<b>{tactic['tactic']}</b>", heading2_style))
                story.append(Paragraph(tactic['description'], normal_style))
                story.append(Paragraph("<b>Técnicas:</b> " + ", ".join(tactic.get('techniques', [])), normal_style))
                story.append(Spacer(1, 0.3*cm))
            story.append(PageBreak())
        
        # PASTA Analysis
        if analysis.get('pasta_analysis'):
            story.append(Paragraph("7. ANÁLISE PASTA (Process for Attack Simulation and Threat Analysis)", heading1_style))
            story.append(Paragraph("Metodologia estruturada em 7 estágios para análise de ameaças", normal_style))
            story.append(Spacer(1, 0.3*cm))
            for stage in analysis['pasta_analysis']:
                story.append(Paragraph(f"<b>{stage['stage']}</b>", heading2_style))
                story.append(Paragraph(f"<b>Descobertas:</b> {stage['findings']}", normal_style))
                story.append(Paragraph(f"<b>Recomendações:</b> {stage['recommendations']}", normal_style))
                story.append(Spacer(1, 0.3*cm))
            story.append(PageBreak())
        
        # Mitigation Controls
        if analysis.get('mitigation_controls'):
            story.append(Paragraph("8. CONTROLES MITIGADORES", heading1_style))
            for control in analysis['mitigation_controls']:
                story.append(Paragraph(f"<b>{control['control_type']}</b> - Prioridade: {control['priority']}", heading2_style))
                story.append(Paragraph(control['description'], normal_style))
                story.append(Paragraph(f"<i>Implementação:</i> {control['implementation_notes']}", normal_style))
                story.append(Spacer(1, 0.3*cm))
    
    # Action Plan
    if analysis.get('action_plan'):
        story.append(Paragraph("9. PLANO DE AÇÃO PRIORITIZADO", heading1_style))
        story.append(Paragraph("Ações recomendadas ordenadas por prioridade e timeline de implementação", normal_style))
        story.append(Spacer(1, 0.3*cm))
        
        # Group by priority
        for priority in ['Critical', 'High', 'Medium', 'Low']:
            priority_actions = [a for a in analysis['action_plan'] if a.get('priority') == priority]
            if priority_actions:
                story.append(Paragraph(f"<b>Prioridade {priority}:</b>", heading2_style))
                for action in priority_actions:
                    story.append(Paragraph(f"<b>Ação:</b> {action['action']}", normal_style))
                    story.append(Paragraph(f"<b>Framework:</b> {action['framework']} | <b>Timeline:</b> {action['timeline']}", normal_style))
                    story.append(Paragraph(f"<b>Responsável:</b> {action['responsible']}", normal_style))
                    story.append(Paragraph(f"<b>Critérios de Sucesso:</b> {action['success_criteria']}", normal_style))
                    story.append(Spacer(1, 0.3*cm))
        story.append(PageBreak())
    
    # Pentest Recommendation
    if analysis.get('pentest_recommendation') and analysis['pentest_recommendation'].get('recommended'):
        story.append(Paragraph("10. RECOMENDAÇÃO DE PENTEST (TESTE DE PENETRAÇÃO)", heading1_style))
        pentest = analysis['pentest_recommendation']
        
        story.append(Paragraph("<b>Justificativa:</b>", heading2_style))
        story.append(Paragraph(pentest['justification'], normal_style))
        story.append(Spacer(1, 0.3*cm))
        
        # Create table for pentest details
        pentest_data = [
            ['Tipo de Pentest', pentest.get('pentest_type', 'N/A')],
            ['Frequência', pentest.get('frequency', 'N/A')],
            ['Momento de Execução', pentest.get('timing', 'N/A')]
        ]
        
        pentest_table = Table(pentest_data, colWidths=[6*cm, 10*cm])
        pentest_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#FF6B00')),
            ('TEXTCOLOR', (0, 0), (0, -1), colors.white),
            ('BACKGROUND', (1, 0), (1, -1), colors.HexColor('#FFF5F0')),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E0E0E0')),
            ('PADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(pentest_table)
        story.append(Spacer(1, 0.3*cm))
        
        story.append(Paragraph("<b>Escopo Recomendado:</b>", heading2_style))
        story.append(Paragraph(pentest.get('scope', 'N/A'), normal_style))
        story.append(PageBreak())
    
    # Final Recommendations
    if analysis.get('final_recommendations'):
        story.append(Paragraph("11. RECOMENDAÇÕES FINAIS", heading1_style))
        story.append(Paragraph(analysis['final_recommendations'], normal_style))
        story.append(PageBreak())
    
    # Footer
    story.append(Paragraph("12. CONCLUSÃO", heading1_style))
    story.append(Paragraph(
        "Este relatório foi gerado automaticamente pelo Sistema de Modelagem de Ameaças do Banco BMG.",
        normal_style
    ))
    story.append(Paragraph(
        "Todos os riscos identificados devem ser avaliados e mitigados antes da implantação em produção.",
        normal_style
    ))
    
    # Build PDF
    doc.build(story)
    
    buffer.seek(0)
    return buffer

def get_risk_color(level: str) -> str:
    """Get color hex for risk level"""
    l = level.lower()
    if 'critical' in l:
        return '#991B1B'
    elif 'high' in l:
        return '#C2410C'
    elif 'medium' in l:
        return '#92400E'
    return '#065F46'
