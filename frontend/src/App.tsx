import { useEffect, useState } from 'react';
import { Activity, BookOpen, ShieldCheck, Users } from 'lucide-react';
import { api } from './api';
import { DocumentationPage } from './components/DocumentationPage';
import { KioskWorkflow } from './components/KioskWorkflow';
import { SupervisorDashboard } from './components/SupervisorDashboard';

export function App() {
  const [view, setView] = useState<'kiosk' | 'supervisor' | 'docs'>('kiosk');
  const [backendOk, setBackendOk] = useState<boolean>(false);

  useEffect(() => {
    api
      .health()
      .then(() => setBackendOk(true))
      .catch(() => setBackendOk(false));
  }, []);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <Activity size={22} color="#38bdf8" />
          <div>
            <div className="brand-title">WRIS — Workforce Readiness Intelligence System</div>
            <div className="brand-sub">Secure — On-Premise</div>
          </div>
        </div>

        <nav className="nav-tabs">
          <button
            type="button"
            className={`nav-tab ${view === 'kiosk' ? 'active' : ''}`}
            onClick={() => setView('kiosk')}
          >
            <Users size={15} /> Employee Kiosk
          </button>
          <button
            type="button"
            className={`nav-tab ${view === 'supervisor' ? 'active' : ''}`}
            onClick={() => setView('supervisor')}
          >
            <ShieldCheck size={15} /> Supervisor &amp; Governance
          </button>
        </nav>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <button
            type="button"
            className={`nav-tab ${view === 'docs' ? 'active' : ''}`}
            onClick={() => setView('docs')}
            style={{ border: '1px solid rgba(148, 163, 184, 0.35)' }}
          >
            <BookOpen size={15} /> Documentation
          </button>

          <div className="status-pill" style={!backendOk ? { background: 'rgba(239,68,68,0.18)', color: '#fca5a5', borderColor: 'rgba(239,68,68,0.4)' } : undefined}>
            <span
              style={{
                width: 7,
                height: 7,
                borderRadius: '50%',
                background: backendOk ? '#34d399' : '#f87171',
              }}
            />
            {backendOk ? 'Local Connected' : 'API Offline'}
          </div>
        </div>
      </header>

      <main className="main-content">
        {view === 'kiosk' ? (
          <KioskWorkflow />
        ) : view === 'supervisor' ? (
          <SupervisorDashboard />
        ) : (
          <DocumentationPage onBackToKiosk={() => setView('kiosk')} />
        )}
      </main>
    </div>
  );
}

export default App;
