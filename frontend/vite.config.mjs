// Vite: servidor de desenvolvimento (yarn start) e build de produção (yarn build -> build/).
import path from 'node:path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(() => {
  return {
    plugins: [react()],
    resolve: {
      alias: { '@': path.resolve(import.meta.dirname, 'src') },
    },
    // Variáveis com prefixo REACT_APP_ (mesmos arquivos .env de antes) ficam em import.meta.env e são
    // embutidas no build. Ordem: .env < .env.local < .env.[modo] < .env.[modo].local < variável do ambiente.
    envPrefix: ['REACT_APP_'],
    server: {
      // Só nesta máquina. Use http://localhost:3000 (o cookie de sessão é gravado para localhost).
      host: '127.0.0.1',
      port: 3000,
      strictPort: true,
    },
    preview: {
      host: '127.0.0.1',
      port: 3000,
      strictPort: true,
    },
    build: {
      outDir: 'build',
      sourcemap: false, // não publica o código-fonte original
    },
  };
});
