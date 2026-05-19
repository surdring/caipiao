import sqlite3 from 'sqlite3';
import fs from 'fs';
import path from 'path';

const CAIPIAO_DB_PATH = path.join(process.cwd(), '..', 'caipiao.db');
const OLD_PREDICTIONS_DB = path.join(process.cwd(), 'predictions.db');

export const dbInit = new sqlite3.Database(CAIPIAO_DB_PATH);

function migrateOldData() {
  if (!fs.existsSync(OLD_PREDICTIONS_DB)) return;

  try {
    const oldDb = new sqlite3.Database(OLD_PREDICTIONS_DB);

    oldDb.serialize(() => {
      oldDb.all(`SELECT name FROM sqlite_master WHERE type='table' AND name='predictions'`, (err, rows) => {
        if (err || rows.length === 0) { oldDb.close(); return; }
      });

      oldDb.all(`SELECT * FROM predictions`, (err, rows: any[]) => {
        if (err || rows.length === 0) { oldDb.close(); return; }

        const stmt = dbInit.prepare(
          `INSERT OR IGNORE INTO predictions (id, date, lottery_type, qimen_data, strategies, stats, saved_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)`
        );

        rows.forEach((r) => {
          stmt.run([r.id, r.date, r.lottery_type, r.qimen_data, r.strategies, r.stats, r.saved_at]);
        });

        stmt.finalize();
      });

      oldDb.all(`SELECT * FROM feedback`, (err, rows: any[]) => {
        if (err || rows.length === 0) { oldDb.close(); return; }

        const stmt = dbInit.prepare(
          `INSERT OR IGNORE INTO feedback (id, prediction_id, strategy_group, is_helpful, created_at)
           VALUES (?, ?, ?, ?, ?)`
        );

        rows.forEach((r) => {
          stmt.run([r.id, r.prediction_id, r.strategy_group, r.is_helpful ? 1 : 0, r.created_at]);
        });

        stmt.finalize((_err: any) => {
          oldDb.close();
        });
      });
    });
  } catch (e) {
    console.warn('迁移旧 predictions.db 数据时发生错误，可忽略:', e);
  }
}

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

    dbInit.run(`CREATE TABLE IF NOT EXISTS auto_predictions (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      draw_date TEXT NOT NULL,
      lottery_type TEXT NOT NULL,
      draw_no TEXT,
      dun_type TEXT,
      ju_number INTEGER,
      dun_ju TEXT,
      yuan TEXT,
      solar_term TEXT,
      day_gan TEXT,
      day_zhi TEXT,
      xun_shou TEXT,
      qimen_data TEXT,
      strategies TEXT,
      stats TEXT,
      process_log TEXT,
      status TEXT DEFAULT 'pending',
      created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(draw_date, lottery_type)
    )`);

    dbInit.run(`CREATE TABLE IF NOT EXISTS reviews (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      prediction_id INTEGER NOT NULL,
      draw_date TEXT NOT NULL,
      lottery_type TEXT NOT NULL,
      draw_no TEXT,
      review_type TEXT DEFAULT 'auto',
      strategy_hits TEXT NOT NULL,
      best_strategy_group INTEGER,
      best_strategy_name TEXT,
      best_hit_count INTEGER,
      total_red_hits INTEGER,
      total_blue_hits INTEGER,
      review_summary TEXT,
      created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(prediction_id)
    )`);
  });

  migrateOldData();
}