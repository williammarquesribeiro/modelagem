# Contexto do ambiente do banco (E12)
#
# Fatos que valem para TODOS os sistemas analisados. O agente de análise recebe cada linha abaixo
# como verdade sobre o ambiente. Uma linha por fato; linhas vazias e linhas que começam com # são ignoradas.
# Mudanças aqui passam por commit e revisão, como código.

O mTLS só está aplicado no app mobile do cliente. Integrações entre sistemas (M2M, balanceador para os pods, serviços em nuvem para bancos de dados on-premises ou OCI) não usam mTLS hoje.
