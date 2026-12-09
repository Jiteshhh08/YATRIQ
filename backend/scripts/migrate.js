import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { Client } from 'pg';

const currentDirectory = path.dirname(fileURLToPath(import.meta.url));
const migrationsDirectory = path.resolve(currentDirectory, '../../database/migrations');
const defaultDatabaseUrl = 'postgres://yatriq:yatriq_local_dev@127.0.0.1:5432/yatriq';

const databaseUrl = process.env.DATABASE_URL || defaultDatabaseUrl;
const client = new Client({ connectionString: databaseUrl });

function checksum(contents) {
  return crypto.createHash('sha256').update(contents).digest('hex');
}

async function main() {
  await client.connect();
  await client.query(`
    CREATE TABLE IF NOT EXISTS schema_migrations (
      filename    text PRIMARY KEY,
      checksum    text NOT NULL,
      applied_at  timestamptz NOT NULL DEFAULT now()
    )
  `);

  const files = fs
    .readdirSync(migrationsDirectory)
    .filter((file) => file.endsWith('.sql'))
    .sort();

  if (files.length === 0) {
    throw new Error(`No migration files found in ${migrationsDirectory}`);
  }

  for (const file of files) {
    const sql = fs.readFileSync(path.join(migrationsDirectory, file), 'utf8');
    const fileChecksum = checksum(sql);
    const existing = await client.query('SELECT checksum FROM schema_migrations WHERE filename = $1', [
      file,
    ]);

    if (existing.rowCount > 0) {
      if (existing.rows[0].checksum !== fileChecksum) {
        throw new Error(
          `Migration '${file}' was modified after it was applied. Add a new migration instead of editing history.`,
        );
      }
      console.log(`skip  ${file}`);
      continue;
    }

    try {
      await client.query('BEGIN');
      await client.query(sql);
      await client.query(
        'INSERT INTO schema_migrations (filename, checksum) VALUES ($1, $2)',
        [file, fileChecksum],
      );
      await client.query('COMMIT');
      console.log(`apply ${file}`);
    } catch (error) {
      await client.query('ROLLBACK');
      throw new Error(`Migration '${file}' failed: ${error.message}`);
    }
  }

  console.log('Migrations up to date.');
}

main()
  .catch((error) => {
    console.error(`Migration failed: ${error.message}`);
    process.exitCode = 1;
  })
  .finally(async () => {
    await client.end();
  });
