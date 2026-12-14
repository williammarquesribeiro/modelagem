import { Button } from '@/components/ui/button';
import { ChevronLeft, ChevronRight } from 'lucide-react';

// Navegação entre páginas das listagens da API (E07). O total vem do cabeçalho X-Total-Count.
export const totalDaResposta = (response) => Number(response.headers?.['x-total-count'] ?? response.data?.length ?? 0);

const Paginacao = ({ pagina, total, porPagina, onMudar, testid = 'paginacao' }) => {
  const paginas = Math.max(1, Math.ceil(total / porPagina));
  if (total <= porPagina) return null;
  return (
    <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: '0.75rem', marginTop: '1rem' }} data-testid={testid}>
      <span style={{ fontSize: '0.875rem', color: 'var(--bmg-text-secondary)' }}>
        Página {pagina} de {paginas} · {total} no total
      </span>
      <Button variant="outline" size="sm" disabled={pagina <= 1} onClick={() => onMudar(pagina - 1)} aria-label="Página anterior">
        <ChevronLeft className="w-4 h-4" />
      </Button>
      <Button variant="outline" size="sm" disabled={pagina >= paginas} onClick={() => onMudar(pagina + 1)} aria-label="Próxima página">
        <ChevronRight className="w-4 h-4" />
      </Button>
    </div>
  );
};

export default Paginacao;
