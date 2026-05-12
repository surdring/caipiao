import sqlite3 from 'sqlite3';
import path from 'path';

const DB_PATH = path.join(process.cwd(), 'predictions.db');
export const dbInit = new sqlite3.Database(DB_PATH);

export function initDb() {
  dbInit.serialize(() => {
    dbInit.run(`CREATE TABLE IF NOT EXISTS predictions (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      date TEXT,
      lottery_type TEXT,
      qimen_data TEXT,
      strategies TEXT,
      stats TEXT,
      saved_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )`);

    dbInit.run(`CREATE TABLE IF NOT EXISTS feedback (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      prediction_id INTEGER,
      strategy_group INTEGER,
      is_helpful BOOLEAN,
      created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )`);
  });
}
