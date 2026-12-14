import { Shield, AlertTriangle, CheckCircle } from 'lucide-react';

const PrintReport = ({ project }) => {
  if (!project || !project.analysis) return null;

  const formatDate = (dateString) => {
    return new Date(dateString).toLocaleDateString('pt-BR', {
      day: '2-digit',
      month: 'long',
      year: 'numeric'
    });
  };

  const getRiskColor = (level) => {
    const l = level?.toLowerCase() || '';
    if (l.includes('critical')) return '#991B1B';
    if (l.includes('high')) return '#C2410C';
    if (l.includes('medium')) return '#92400E';
    return '#065F46';
  };

  return (
    <div className="print-report" style={{ display: 'none' }}>
      {/* Cabeçalho */}
      <div className="print-header-content" style={{ marginBottom: '2rem', paddingBottom: '1.5rem', borderBottom: '4px solid #FF6B00' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start' }}>
          <div>
            <h1 style={{ fontSize: '28pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '0.5rem' }}>
              Banco BMG
            </h1>
            <h2 style={{ fontSize: '18pt', color: '#FF6B00', fontWeight: '600', marginBottom: '0.25rem' }}>
              Relatório de Modelagem de Ameaças
            </h2>
            <p style={{ fontSize: '11pt', color: '#666' }}>Segurança by Design - Análise de Riscos Cibernéticos</p>
          </div>
          <div style={{ textAlign: 'right', fontSize: '10pt', color: '#666' }}>
            <p><strong>Data do Relatório:</strong> {formatDate(new Date())}</p>
            <p><strong>Data da Análise:</strong> {formatDate(project.updated_at)}</p>
            <p><strong>ID do Projeto:</strong> {project.id.substring(0, 8)}</p>
            {project.analise_status === 'aprovada' && (
              <p><strong>Aprovada por:</strong> {project.analise_meta?.aprovada_por}</p>
            )}
          </div>
        </div>
        {project.analise_status === 'rascunho' && (
          <div style={{ marginTop: '1rem', padding: '0.75rem', border: '3px solid #B91C1C', color: '#B91C1C', fontWeight: 700, fontSize: '14pt', textAlign: 'center' }}>
            RASCUNHO: análise ainda não revisada e aprovada. Não vale como laudo.
          </div>
        )}
      </div>

      {/* Informações do Projeto */}
      <div style={{ marginBottom: '2.5rem' }}>
        <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
          1. INFORMAÇÕES DO PROJETO
        </h2>
        
        <div style={{ marginBottom: '1rem' }}>
          <h3 style={{ fontSize: '14pt', fontWeight: '600', marginBottom: '0.5rem' }}>Nome do Projeto</h3>
          <p style={{ fontSize: '12pt' }}>{project.name}</p>
        </div>

        <div style={{ marginBottom: '1rem' }}>
          <h3 style={{ fontSize: '14pt', fontWeight: '600', marginBottom: '0.5rem' }}>Descrição</h3>
          <p style={{ fontSize: '11pt', lineHeight: '1.6' }}>{project.description}</p>
        </div>

        <div style={{ marginBottom: '1rem' }}>
          <h3 style={{ fontSize: '14pt', fontWeight: '600', marginBottom: '0.5rem' }}>Escopo</h3>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.75rem' }}>
            {project.scope.has_cash_flow && (
              <span style={{ padding: '0.25rem 0.75rem', background: '#FEF3C7', border: '1px solid #F59E0B', borderRadius: '4px', fontSize: '10pt' }}>
                Cash Flow (Entrada/Saída de Dinheiro)
              </span>
            )}
            {project.scope.has_external_access && (
              <span style={{ padding: '0.25rem 0.75rem', background: '#DBEAFE', border: '1px solid #3B82F6', borderRadius: '4px', fontSize: '10pt' }}>
                Acesso Externo (Web/API/Mobile)
              </span>
            )}
            {project.scope.has_auth_flow && (
              <span style={{ padding: '0.25rem 0.75rem', background: '#E9D5FF', border: '1px solid #A855F7', borderRadius: '4px', fontSize: '10pt' }}>
                Autenticação/Autorização
              </span>
            )}
          </div>
          {project.scope.description && (
            <p style={{ fontSize: '10pt', color: '#666', marginTop: '0.5rem' }}>{project.scope.description}</p>
          )}
        </div>

        {project.architecture_components.length > 0 && (
          <div style={{ marginBottom: '1rem' }}>
            <h3 style={{ fontSize: '14pt', fontWeight: '600', marginBottom: '0.5rem' }}>Componentes de Arquitetura</h3>
            <ul style={{ paddingLeft: '1.5rem', fontSize: '10pt' }}>
              {project.architecture_components.map((comp, idx) => (
                <li key={idx} style={{ marginBottom: '0.25rem' }}>{comp}</li>
              ))}
            </ul>
          </div>
        )}

        {project.integrations.length > 0 && (
          <div style={{ marginBottom: '1rem' }}>
            <h3 style={{ fontSize: '14pt', fontWeight: '600', marginBottom: '0.5rem' }}>Integrações Externas</h3>
            <ul style={{ paddingLeft: '1.5rem', fontSize: '10pt' }}>
              {project.integrations.map((integ, idx) => (
                <li key={idx} style={{ marginBottom: '0.25rem' }}>{integ}</li>
              ))}
            </ul>
          </div>
        )}

        {project.data_types.length > 0 && (
          <div style={{ marginBottom: '1rem' }}>
            <h3 style={{ fontSize: '14pt', fontWeight: '600', marginBottom: '0.5rem' }}>Tipos de Dados Manipulados</h3>
            <ul style={{ paddingLeft: '1.5rem', fontSize: '10pt' }}>
              {project.data_types.map((dt, idx) => (
                <li key={idx} style={{ marginBottom: '0.25rem' }}>{dt}</li>
              ))}
            </ul>
          </div>
        )}

        {project.data_flow_description && (
          <div style={{ marginBottom: '1rem' }}>
            <h3 style={{ fontSize: '14pt', fontWeight: '600', marginBottom: '0.5rem' }}>Diagrama de Fluxo de Dados (DFD)</h3>
            <p style={{ fontSize: '10pt', lineHeight: '1.6', padding: '0.75rem', background: '#F9FAFB', borderLeft: '3px solid #FF6B00', borderRadius: '4px' }}>
              {project.data_flow_description}
            </p>
          </div>
        )}
      </div>

      {/* Classificação de Risco */}
      <div style={{ marginBottom: '2.5rem', pageBreakInside: 'avoid' }}>
        <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
          2. CLASSIFICAÇÃO GERAL DE RISCO
        </h2>
        <div style={{ padding: '1.5rem', background: '#FFF5F0', border: `3px solid ${getRiskColor(project.analysis.risk_score)}`, borderRadius: '8px' }}>
          <h3 style={{ fontSize: '18pt', fontWeight: '700', color: getRiskColor(project.analysis.risk_score), marginBottom: '0.5rem' }}>
            Nível de Risco: {project.analysis.risk_score}
          </h3>
          <p style={{ fontSize: '11pt', lineHeight: '1.6' }}>{project.analysis.summary}</p>
        </div>
      </div>

      {/* Ativos Críticos */}
      {project.analysis.critical_assets.length > 0 && (
        <div style={{ marginBottom: '2.5rem', pageBreakInside: 'avoid' }}>
          <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
            3. ATIVOS CRÍTICOS IDENTIFICADOS
          </h2>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
            {project.analysis.critical_assets.map((asset, idx) => (
              <div key={idx} style={{ padding: '0.75rem', background: '#FFF5F0', borderLeft: '3px solid #FF6B00', fontSize: '10pt' }}>
                {asset}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Vetores de Ameaça STRIDE */}
      <div style={{ marginBottom: '2.5rem', pageBreakBefore: 'always' }}>
        <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
          4. VETORES DE AMEAÇA (STRIDE)
        </h2>
        {project.analysis.threat_vectors.map((threat, idx) => (
          <div key={idx} style={{ marginBottom: '1.5rem', padding: '1rem', border: '1px solid #E0E0E0', borderRadius: '6px', pageBreakInside: 'avoid' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', marginBottom: '0.75rem' }}>
              <h3 style={{ fontSize: '13pt', fontWeight: '600', color: '#1A1A1A' }}>{threat.category}</h3>
              <div style={{ display: 'flex', gap: '0.5rem' }}>
                <span style={{ padding: '0.25rem 0.5rem', background: '#FEF3C7', border: '1px solid #F59E0B', borderRadius: '4px', fontSize: '9pt', fontWeight: '600' }}>
                  Probabilidade: {threat.likelihood}
                </span>
                <span style={{ padding: '0.25rem 0.5rem', background: '#FEE2E2', border: `1px solid ${getRiskColor(threat.impact)}`, borderRadius: '4px', fontSize: '9pt', fontWeight: '600' }}>
                  Impacto: {threat.impact}
                </span>
              </div>
            </div>
            <p style={{ fontSize: '10pt', lineHeight: '1.5', marginBottom: '0.75rem' }}>{threat.description}</p>
            <div style={{ paddingLeft: '1rem', borderLeft: '2px solid #E0E0E0' }}>
              <p style={{ fontSize: '9pt', fontWeight: '600', marginBottom: '0.25rem', color: '#666' }}>Componentes Afetados:</p>
              <ul style={{ paddingLeft: '1rem', fontSize: '9pt', margin: 0 }}>
                {threat.affected_components.map((comp, i) => (
                  <li key={i}>{comp}</li>
                ))}
              </ul>
            </div>
          </div>
        ))}
      </div>

      {/* Riscos OWASP */}
      {project.analysis.owasp_risks.length > 0 && (
        <div style={{ marginBottom: '2.5rem', pageBreakBefore: 'always' }}>
          <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
            5. RISCOS OWASP TOP 10
          </h2>
          {project.analysis.owasp_risks.map((risk, idx) => (
            <div key={idx} style={{ marginBottom: '1.5rem', padding: '1rem', border: `2px solid ${getRiskColor(risk.severity)}`, borderRadius: '6px', pageBreakInside: 'avoid' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', marginBottom: '0.5rem' }}>
                <h3 style={{ fontSize: '12pt', fontWeight: '600', color: '#1A1A1A' }}>{risk.risk_name}</h3>
                <span style={{ padding: '0.25rem 0.75rem', background: '#FEE2E2', color: getRiskColor(risk.severity), border: `1px solid ${getRiskColor(risk.severity)}`, borderRadius: '4px', fontSize: '10pt', fontWeight: '600' }}>
                  {risk.severity}
                </span>
              </div>
              <p style={{ fontSize: '10pt', lineHeight: '1.5' }}>{risk.description}</p>
            </div>
          ))}
        </div>
      )}

      {/* Táticas MITRE ATT&CK */}
      {project.analysis.mitre_tactics.length > 0 && (
        <div style={{ marginBottom: '2.5rem', pageBreakBefore: 'always' }}>
          <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
            6. TÁTICAS E TÉCNICAS MITRE ATT&CK  
          </h2>
          {project.analysis.mitre_tactics.map((tactic, idx) => (
            <div key={idx} style={{ marginBottom: '1.5rem', padding: '1rem', border: '1px solid #E0E0E0', borderRadius: '6px', pageBreakInside: 'avoid' }}>
              <h3 style={{ fontSize: '12pt', fontWeight: '600', color: '#FF6B00', marginBottom: '0.5rem' }}>{tactic.tactic}</h3>
              <p style={{ fontSize: '10pt', lineHeight: '1.5', marginBottom: '0.75rem' }}>{tactic.description}</p>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                {tactic.techniques.map((tech, i) => (
                  <span key={i} style={{ padding: '0.25rem 0.5rem', background: '#F3F4F6', border: '1px solid #D1D5DB', borderRadius: '4px', fontSize: '9pt' }}>
                    {tech}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Análise PASTA */}
      {project.analysis.pasta_analysis && project.analysis.pasta_analysis.length > 0 && (
        <div style={{ marginBottom: '2.5rem', pageBreakBefore: 'always' }}>
          <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
            7. ANÁLISE PASTA (Process for Attack Simulation and Threat Analysis)
          </h2>
          <p style={{ fontSize: '10pt', marginBottom: '1.5rem', fontStyle: 'italic', color: '#666' }}>
            Metodologia estruturada em 7 estágios para simulação de ataques e análise de ameaças
          </p>
          {project.analysis.pasta_analysis.map((stage, idx) => (
            <div key={idx} style={{ marginBottom: '1.5rem', padding: '1rem', border: '1px solid #E0E0E0', borderLeft: '4px solid #FF6B00', borderRadius: '6px', pageBreakInside: 'avoid' }}>
              <h3 style={{ fontSize: '12pt', fontWeight: '600', color: '#FF6B00', marginBottom: '0.75rem' }}>{stage.stage}</h3>
              <div style={{ marginBottom: '0.75rem' }}>
                <p style={{ fontSize: '9pt', fontWeight: '600', marginBottom: '0.25rem', color: '#666', textTransform: 'uppercase' }}>Descobertas:</p>
                <p style={{ fontSize: '10pt', lineHeight: '1.5' }}>{stage.findings}</p>
              </div>
              <div style={{ padding: '0.75rem', background: '#FFF5F0', borderRadius: '4px' }}>
                <p style={{ fontSize: '9pt', fontWeight: '600', marginBottom: '0.25rem', color: '#666', textTransform: 'uppercase' }}>Recomendações:</p>
                <p style={{ fontSize: '10pt', lineHeight: '1.5' }}>{stage.recommendations}</p>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Recomendações de Controles Mitigadores */}
      <div style={{ marginBottom: '2.5rem', pageBreakBefore: 'always' }}>
        <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
          8. RECOMENDAÇÕES DE CONTROLES MITIGADORES
        </h2>
        <p style={{ fontSize: '10pt', marginBottom: '1.5rem', fontStyle: 'italic', color: '#666' }}>
          As seguintes medidas de segurança são recomendadas para mitigar os riscos identificados:
        </p>
        {project.analysis.mitigation_controls.map((control, idx) => (
          <div key={idx} style={{ marginBottom: '1.5rem', padding: '1.5rem', border: '1px solid #E0E0E0', borderRadius: '6px', background: '#FAFAFA', pageBreakInside: 'avoid' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', marginBottom: '1rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                <CheckCircle style={{ width: '20px', height: '20px', color: '#FF6B00' }} />
                <div>
                  <h3 style={{ fontSize: '13pt', fontWeight: '600', color: '#1A1A1A', marginBottom: '0.25rem' }}>
                    {control.control_type}
                  </h3>
                  <p style={{ fontSize: '10pt', color: '#666', margin: 0 }}>{control.description}</p>
                </div>
              </div>
              <span style={{ padding: '0.25rem 0.75rem', background: control.priority.toLowerCase().includes('critical') ? '#FEE2E2' : '#FEF3C7', color: getRiskColor(control.priority), border: `1px solid ${getRiskColor(control.priority)}`, borderRadius: '4px', fontSize: '9pt', fontWeight: '600', whiteSpace: 'nowrap' }}>
                Prioridade: {control.priority}
              </span>
            </div>
            <div style={{ padding: '1rem', background: 'white', borderLeft: '3px solid #FF6B00', borderRadius: '4px' }}>
              <p style={{ fontSize: '9pt', fontWeight: '600', marginBottom: '0.5rem', color: '#666', textTransform: 'uppercase' }}>Notas de Implementação:</p>
              <p style={{ fontSize: '10pt', lineHeight: '1.6', margin: 0 }}>{control.implementation_notes}</p>
            </div>
          </div>
        ))}
      </div>

      {/* Action Plan */}
      {project.analysis.action_plan && project.analysis.action_plan.length > 0 && (
        <div style={{ marginBottom: '2.5rem', pageBreakBefore: 'always' }}>
          <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
            9. PLANO DE AÇÃO PRIORITIZADO
          </h2>
          <p style={{ fontSize: '10pt', marginBottom: '1.5rem', fontStyle: 'italic', color: '#666' }}>
            Ações ordenadas por prioridade para garantir a implementação das recomendações de segurança
          </p>
          
          {['Critical', 'High', 'Medium', 'Low'].map(priority => {
            const actions = project.analysis.action_plan.filter(a => a.priority === priority);
            if (actions.length === 0) return null;
            
            return (
              <div key={priority} style={{ marginBottom: '1.5rem' }}>
                <h3 style={{ fontSize: '13pt', fontWeight: '600', color: getRiskColor(priority), marginBottom: '0.75rem' }}>
                  Prioridade {priority} ({actions.length} {actions.length === 1 ? 'Ação' : 'Ações'})
                </h3>
                {actions.map((action, idx) => (
                  <div key={idx} style={{ marginBottom: '1rem', padding: '1rem', border: '1px solid #E0E0E0', borderLeft: `4px solid ${getRiskColor(priority)}`, borderRadius: '6px', pageBreakInside: 'avoid' }}>
                    <p style={{ fontSize: '11pt', fontWeight: '600', marginBottom: '0.5rem' }}>{action.action}</p>
                    <p style={{ fontSize: '9pt', marginBottom: '0.25rem' }}>
                      <strong>Framework:</strong> {action.framework} | <strong>Timeline:</strong> {action.timeline}
                    </p>
                    <p style={{ fontSize: '9pt', marginBottom: '0.25rem' }}>
                      <strong>Responsável:</strong> {action.responsible}
                    </p>
                    <p style={{ fontSize: '9pt' }}>
                      <strong>Critérios de Sucesso:</strong> {action.success_criteria}
                    </p>
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      )}

      {/* Pentest Recommendation */}
      {project.analysis.pentest_recommendation && project.analysis.pentest_recommendation.recommended && (
        <div style={{ marginBottom: '2.5rem', pageBreakBefore: 'always' }}>
          <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
            10. RECOMENDAÇÃO DE PENTEST (TESTE DE PENETRAÇÃO)
          </h2>
          <div style={{ padding: '1.5rem', background: '#FEF2F2', border: '2px solid #EF4444', borderRadius: '8px', marginBottom: '1rem' }}>
            <h3 style={{ fontSize: '12pt', fontWeight: '600', color: '#991B1B', marginBottom: '0.75rem' }}>Justificativa</h3>
            <p style={{ fontSize: '10pt', lineHeight: '1.6' }}>{project.analysis.pentest_recommendation.justification}</p>
          </div>
          
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '1rem', marginBottom: '1rem' }}>
            <div style={{ padding: '0.75rem', border: '1px solid #E0E0E0', borderRadius: '6px' }}>
              <p style={{ fontSize: '9pt', fontWeight: '600', color: '#666', marginBottom: '0.25rem' }}>Tipo de Pentest</p>
              <p style={{ fontSize: '11pt', fontWeight: '600' }}>{project.analysis.pentest_recommendation.pentest_type}</p>
            </div>
            <div style={{ padding: '0.75rem', border: '1px solid #E0E0E0', borderRadius: '6px' }}>
              <p style={{ fontSize: '9pt', fontWeight: '600', color: '#666', marginBottom: '0.25rem' }}>Frequência</p>
              <p style={{ fontSize: '11pt', fontWeight: '600' }}>{project.analysis.pentest_recommendation.frequency}</p>
            </div>
            <div style={{ padding: '0.75rem', border: '1px solid #E0E0E0', borderRadius: '6px' }}>
              <p style={{ fontSize: '9pt', fontWeight: '600', color: '#666', marginBottom: '0.25rem' }}>Momento</p>
              <p style={{ fontSize: '11pt', fontWeight: '600' }}>{project.analysis.pentest_recommendation.timing}</p>
            </div>
          </div>
          
          <div style={{ padding: '1rem', background: '#F9FAFB', borderLeft: '4px solid #EF4444', borderRadius: '6px' }}>
            <p style={{ fontSize: '9pt', fontWeight: '600', color: '#666', marginBottom: '0.5rem', textTransform: 'uppercase' }}>Escopo Recomendado:</p>
            <p style={{ fontSize: '10pt', lineHeight: '1.6' }}>{project.analysis.pentest_recommendation.scope}</p>
          </div>
        </div>
      )}

      {/* Final Recommendations */}
      {project.analysis.final_recommendations && (
        <div style={{ marginBottom: '2.5rem', pageBreakBefore: 'always' }}>
          <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
            11. RECOMENDAÇÕES FINAIS
          </h2>
          <div style={{ padding: '1.5rem', background: '#FFF5F0', border: '2px solid #FF6B00', borderRadius: '8px' }}>
            <p style={{ fontSize: '11pt', lineHeight: '1.6', whiteSpace: 'pre-wrap' }}>
              {project.analysis.final_recommendations}
            </p>
          </div>
        </div>
      )}

      {/* Conclusão */}
      <div style={{ marginBottom: '2.5rem', pageBreakBefore: 'always' }}>
        <h2 style={{ fontSize: '16pt', fontWeight: '700', color: '#1A1A1A', marginBottom: '1rem', borderBottom: '2px solid #FF6B00', paddingBottom: '0.5rem' }}>
          12. CONCLUSÃO E PRÓXIMOS PASSOS
        </h2>
        <div style={{ padding: '1.5rem', background: '#FFF5F0', border: '1px solid #FF6B00', borderRadius: '6px' }}>
          <p style={{ fontSize: '11pt', lineHeight: '1.6', marginBottom: '1rem' }}>
            Esta análise identificou <strong>{project.analysis.threat_vectors.length} vetores de ameaça</strong>, 
            <strong> {project.analysis.owasp_risks.length} riscos OWASP</strong> e 
            <strong> {project.analysis.mitigation_controls.length} controles de segurança recomendados</strong> para o projeto "{project.name}".
          </p>
          <p style={{ fontSize: '11pt', lineHeight: '1.6', marginBottom: '1rem' }}>
            O nível de risco geral foi classificado como <strong style={{ color: getRiskColor(project.analysis.risk_score) }}>{project.analysis.risk_score}</strong>, 
            requerendo atenção imediata na implementação dos controles de segurança recomendados, especialmente aqueles marcados como prioridade Critical e High.
          </p>
          <p style={{ fontSize: '11pt', lineHeight: '1.6' }}>
            Recomenda-se que a equipe de desenvolvimento trabalhe em conjunto com a equipe de segurança da informação para implementar 
            os controles sugeridos antes do deployment em ambiente de produção.
          </p>
        </div>
      </div>

      {/* Rodapé */}
      <div style={{ marginTop: '3rem', paddingTop: '1.5rem', borderTop: '1px solid #E0E0E0', textAlign: 'center', fontSize: '9pt', color: '#666' }}>
        <p style={{ marginBottom: '0.25rem' }}>
          <strong>Banco BMG - Sistema de Modelagem de Ameaças</strong>
        </p>
        <p style={{ marginBottom: '0.25rem' }}>Relatório gerado automaticamente em {formatDate(new Date())}</p>
        <p style={{ fontSize: '8pt', fontStyle: 'italic' }}>Este documento é confidencial e destinado exclusivamente para uso interno do Banco BMG</p>
      </div>
    </div>
  );
};

export default PrintReport;