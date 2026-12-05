import React, { useEffect, useId, useRef } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';

// Global reference-counted scroll lock & modal stack so nested/stacked modals never leak scroll locks
const openModalStack: string[] = [];
let savedBodyOverflow: string | null = null;
let savedHtmlOverflow: string | null = null;
let savedBodyPaddingRight: string | null = null;

function lockBackgroundScroll(modalId: string) {
  if (!openModalStack.includes(modalId)) {
    openModalStack.push(modalId);
  }
  if (openModalStack.length === 1 && typeof document !== 'undefined') {
    const html = document.documentElement;
    const body = document.body;
    savedHtmlOverflow = html.style.overflow;
    savedBodyOverflow = body.style.overflow;
    savedBodyPaddingRight = body.style.paddingRight;

    const scrollbarWidth = Math.max(0, window.innerWidth - html.clientWidth);
    html.style.overflow = 'hidden';
    body.style.overflow = 'hidden';
    if (scrollbarWidth > 0) {
      const currentPad = parseFloat(window.getComputedStyle(body).paddingRight || '0') || 0;
      body.style.paddingRight = `${currentPad + scrollbarWidth}px`;
    }
  }
}

function unlockBackgroundScroll(modalId: string) {
  const idx = openModalStack.lastIndexOf(modalId);
  if (idx !== -1) {
    openModalStack.splice(idx, 1);
  }
  if (openModalStack.length === 0 && typeof document !== 'undefined') {
    const html = document.documentElement;
    const body = document.body;
    html.style.overflow = savedHtmlOverflow ?? '';
    body.style.overflow = savedBodyOverflow ?? '';
    body.style.paddingRight = savedBodyPaddingRight ?? '';
    savedHtmlOverflow = null;
    savedBodyOverflow = null;
    savedBodyPaddingRight = null;
  }
}

export type ModalSize = 'sm' | 'md' | 'lg' | 'xl' | '2xl' | '3xl' | '4xl' | '6xl';

const SIZE_CLASSES: Record<ModalSize, string> = {
  sm: 'max-w-sm',
  md: 'max-w-md',
  lg: 'max-w-lg',
  xl: 'max-w-xl',
  '2xl': 'max-w-2xl',
  '3xl': 'max-w-3xl',
  '4xl': 'max-w-4xl',
  '6xl': 'max-w-6xl',
};

export interface ModalProps {
  open: boolean;
  onClose?: () => void;
  title?: React.ReactNode;
  subtitle?: React.ReactNode;
  headerExtra?: React.ReactNode;
  /** Optional extra pinned band directly under header (e.g. workspace tabs) that stays fixed while body scrolls */
  subheader?: React.ReactNode;
  footer?: React.ReactNode;
  children: React.ReactNode;
  size?: ModalSize;
  /** Wrap dialog content in a semantic <form onSubmit={...}> so pinned footer submit buttons work naturally */
  onSubmit?: (e: React.FormEvent) => void;
  busy?: boolean;
  closeOnBackdrop?: boolean;
  closeOnEscape?: boolean;
  showCloseButton?: boolean;
  borderClassName?: string;
  bodyClassName?: string;
  zIndexClassName?: string;
  hideHeader?: boolean;
}

export const Modal: React.FC<ModalProps> = ({
  open,
  onClose,
  title,
  subtitle,
  headerExtra,
  subheader,
  footer,
  children,
  size = 'lg',
  onSubmit,
  busy = false,
  closeOnBackdrop = true,
  closeOnEscape = true,
  showCloseButton = true,
  borderClassName = 'border-slate-200 dark:border-slate-800',
  bodyClassName = 'space-y-4',
  zIndexClassName = 'z-50',
  hideHeader = false,
}) => {
  const modalId = useId();
  const bodyRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    lockBackgroundScroll(modalId);
    return () => {
      unlockBackgroundScroll(modalId);
    };
  }, [open, modalId]);

  useEffect(() => {
    if (!open || !onClose || !closeOnEscape) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || busy) return;
      // Only close the top-most open modal when stacked
      if (openModalStack[openModalStack.length - 1] === modalId) {
        e.stopPropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open, onClose, closeOnEscape, busy, modalId]);

  if (!open) return null;

  const panelClassName = [
    'w-full min-w-0 flex flex-col overflow-hidden rounded-2xl',
    'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100',
    'border shadow-2xl animate-modal-enter',
    'max-h-[calc(100dvh-20px)] sm:max-h-[calc(100dvh-40px)]',
    SIZE_CLASSES[size],
    borderClassName,
  ].join(' ');

  const innerContent = (
    <>
      {!hideHeader && (title || subtitle || headerExtra || (onClose && showCloseButton)) && (
        <div className="shrink-0 flex items-start justify-between gap-3 border-b border-slate-100 dark:border-slate-800 px-4 sm:px-6 py-4 bg-white dark:bg-slate-900">
          <div className="min-w-0 flex-1">
            {title && (
              <div className="text-base sm:text-lg font-bold text-slate-900 dark:text-white leading-snug">
                {title}
              </div>
            )}
            {subtitle && (
              <div className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 leading-relaxed">
                {subtitle}
              </div>
            )}
          </div>
          <div className="shrink-0 flex items-center gap-2">
            {headerExtra}
            {onClose && showCloseButton && (
              <button
                type="button"
                disabled={busy}
                onClick={onClose}
                aria-label="Close dialog"
                className="inline-flex items-center justify-center rounded-lg p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 dark:hover:text-slate-200 dark:hover:bg-slate-800 disabled:opacity-40"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      )}

      {subheader && (
        <div className="shrink-0 border-b border-slate-100 dark:border-slate-800 px-4 sm:px-6 py-2.5 bg-slate-50/70 dark:bg-slate-900/90">
          {subheader}
        </div>
      )}

      <div
        ref={bodyRef}
        tabIndex={-1}
        className={`flex-1 min-h-0 overflow-y-auto overflow-x-hidden overscroll-contain px-4 sm:px-6 py-4 pb-5 focus:outline-none ${bodyClassName}`}
      >
        {children}
      </div>

      {footer && (
        <div className="shrink-0 border-t border-slate-100 dark:border-slate-800 px-4 sm:px-6 py-3.5 bg-slate-50/80 dark:bg-slate-900/95 flex flex-wrap items-center justify-end gap-2">
          {footer}
        </div>
      )}
    </>
  );

  const backdrop = (
    <div
      className={`fixed inset-0 ${zIndexClassName} flex items-center justify-center p-2.5 sm:p-5 bg-slate-950/65 backdrop-blur-sm animate-backdrop-enter overflow-hidden`}
      onMouseDown={(e) => {
        if (
          closeOnBackdrop &&
          !busy &&
          onClose &&
          e.target === e.currentTarget &&
          openModalStack[openModalStack.length - 1] === modalId
        ) {
          onClose();
        }
      }}
    >
      {onSubmit ? (
        <form
          role="dialog"
          aria-modal="true"
          onSubmit={onSubmit}
          className={panelClassName}
          onMouseDown={(e) => e.stopPropagation()}
        >
          {innerContent}
        </form>
      ) : (
        <div
          role="dialog"
          aria-modal="true"
          className={panelClassName}
          onMouseDown={(e) => e.stopPropagation()}
        >
          {innerContent}
        </div>
      )}
    </div>
  );

  if (typeof document !== 'undefined' && document.body) {
    return createPortal(backdrop, document.body);
  }
  return backdrop;
};
