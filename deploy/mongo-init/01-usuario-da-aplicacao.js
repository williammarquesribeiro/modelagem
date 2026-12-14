// Roda uma vez, na primeira subida do MongoDB (volume vazio).
// Cria o usuário que o backend usa: lê e escreve só no banco da aplicação, sem poder de administrador.
const banco = process.env.MONGO_INITDB_DATABASE;

db.getSiblingDB(banco).createUser({
  user: process.env.MONGO_APP_USER,
  pwd: process.env.MONGO_APP_PASSWORD,
  roles: [{ role: "readWrite", db: banco }],
});
