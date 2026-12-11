import { createContext, useContext } from 'react';

export const ToastContext = createContext({ showToast: () => {} });

// showToast(text, { kind: 'success' | 'error' | 'info' | 'award', emoji, action: { label, onClick } })
export function useToast() {
  return useContext(ToastContext);
}
