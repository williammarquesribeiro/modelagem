// Mensagem de erro da API sempre como texto. Erro de validação (422) vem como lista de objetos,
// e passar isso direto para o toast quebraria a tela.
const CAMPOS = {
  name: 'nome',
  email: 'email',
  password: 'senha',
  new_password: 'nova senha',
  current_password: 'senha atual',
  description: 'descrição',
  data_flow_description: 'fluxo de dados',
  architecture_components: 'componentes',
  integrations: 'integrações',
  data_types: 'tipos de dados',
};

export const mensagemDeErro = (error, padrao = 'Ocorreu um erro') => {
  const detalhe = error?.response?.data?.detail;
  if (typeof detalhe === 'string' && detalhe) return detalhe;
  if (Array.isArray(detalhe) && detalhe.length) {
    const item = detalhe[0];
    const campo = Array.isArray(item?.loc) ? item.loc[item.loc.length - 1] : null;
    const nome = CAMPOS[campo] || campo;
    const msg = typeof item?.msg === 'string' ? item.msg.replace(/^Value error, /, '') : '';
    if (/at most|no máximo|too long|should have at most/i.test(msg)) return `O campo ${nome} passou do tamanho máximo.`;
    return nome ? `Campo ${nome} inválido: ${msg}` : msg || padrao;
  }
  return padrao;
};
