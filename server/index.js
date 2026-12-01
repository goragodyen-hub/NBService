require('dotenv').config();

const path = require('path');
const express = require('express');
const cookieParser = require('cookie-parser');

const { expireOverdueSessions } = require('./db');
const authRoutes = require('./routes/auth');
const notebooksRoutes = require('./routes/notebooks');
const adminRoutes = require('./routes/admin');

const app = express();
const PORT = Number(process.env.PORT) || 4000;

app.use(express.json({ limit: '1mb' }));
app.use(cookieParser());
app.use(express.static(path.join(__dirname, '..', 'public')));

app.get('/notebook.html', (req, res) => {
  res.redirect('/dashboard.html');
});

app.get('/api/health', (req, res) => {
  res.json({ status: 'ok', timestamp: new Date().toISOString() });
});

app.use('/api/auth', authRoutes);
app.use('/api/notebooks', notebooksRoutes);
app.use('/api/admin', adminRoutes);

app.use((err, req, res, next) => {
  console.error('Unhandled error:', err);
  res.status(500).json({ error: 'เกิดข้อผิดพลาดภายในเซิร์ฟเวอร์' });
});

// Periodically expire overdue 4-hour user sessions every 60 seconds
const timer = setInterval(expireOverdueSessions, 60 * 1000);
timer.unref();

app.listen(PORT, () => {
  console.log(`Enterprise Notebook Login Gate running at http://localhost:${PORT}`);
});
