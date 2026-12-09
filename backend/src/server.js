import express from 'express';

const app = express();
const port = Number(process.env.PORT) || 3001;

app.get('/health', (_request, response) => {
  response.json({ status: 'ok', service: 'yat riq-api' });
});

app.listen(port, () => {
  console.log(`YATRIQ API listening on port ${port}`);
});
