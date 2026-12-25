import React from 'react';
import { Eye } from 'lucide-react';

interface DrishtiLogoProps {
  compact?: boolean;
  dark?: boolean;
  subtitle?: string;
}

export const DrishtiLogo: React.FC<DrishtiLogoProps> = ({
  compact = false,
  dark = false,
  subtitle = 'Interactive Coding & Learning Platform',
}) => (
  <div className="flex items-center gap-3 min-w-0">
    <div className="w-9 h-9 rounded-xl bg-[#F06418] flex items-center justify-center shadow-sm shrink-0">
      <Eye className="w-5 h-5 text-white" />
    </div>
    {!compact && (
      <div className="min-w-0">
        <div className="flex items-center gap-1.5">
          <span className={`font-bold text-base tracking-tight leading-none ${dark ? 'text-white' : 'text-neutral-900 dark:text-white'}`}>
            DRISHTI
          </span>
          <span className="text-[11px] font-semibold px-1.5 py-0.5 rounded bg-orange-500/15 text-orange-600 dark:text-orange-400">
            दृष्टि
          </span>
        </div>
        <div className={`text-[11px] truncate mt-0.5 ${dark ? 'text-neutral-400' : 'text-neutral-500 dark:text-neutral-400'}`}>
          {subtitle}
        </div>
      </div>
    )}
  </div>
);
