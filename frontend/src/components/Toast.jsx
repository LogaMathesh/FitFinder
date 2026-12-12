import React, { useCallback, useMemo, useRef, useState } from 'react';
import { CheckCircle2, Info, X, XCircle } from 'lucide-react';
import './Toast.css';
import { ToastContext } from '../lib/toast';

const ICONS = { success: CheckCircle2, error: XCircle, info: Info, award: null };
const DURATION_MS = 4500;

// Small, non-blocking notifications (replaces window.alert).
// showToast(text, { kind: 'success' | 'error' | 'info' | 'award', emoji, action: { label, onClick } })
export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const nextId = useRef(1);

  const dismiss = useCallback((id) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const showToast = useCallback((text, options = {}) => {
    const id = nextId.current++;
    setToasts((current) => [...current.slice(-3), { id, text, kind: 'info', ...options }]);
    window.setTimeout(() => dismiss(id), options.duration || DURATION_MS);
    return id;
  }, [dismiss]);

  const value = useMemo(() => ({ showToast }), [showToast]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toast-region" aria-live="polite" aria-atomic="false">
        {toasts.map((toast) => {
          const Icon = ICONS[toast.kind];
          return (
            <div key={toast.id} className={`toast toast-${toast.kind}`} role={toast.kind === 'error' ? 'alert' : 'status'}>
              {toast.emoji
                ? <span className="toast-emoji" aria-hidden="true">{toast.emoji}</span>
                : Icon && <Icon size={18} aria-hidden="true" />}
              <span className="toast-text">{toast.text}</span>
              {toast.action && (
                <button
                  type="button"
                  className="toast-action"
                  onClick={() => {
                    toast.action.onClick();
                    dismiss(toast.id);
                  }}
                >
                  {toast.action.label}
                </button>
              )}
              <button type="button" className="toast-close" onClick={() => dismiss(toast.id)} aria-label="Dismiss notification">
                <X size={16} />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}
