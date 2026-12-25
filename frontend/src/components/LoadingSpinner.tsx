import React from 'react';

export const LoadingSpinner: React.FC<{ label?: string }> = ({ label = 'Loading DRISHTI...' }) => (
  <div className="flex flex-col items-center justify-center py-16 gap-3">
    <div className="h-9 w-9 animate-spin rounded-full border-[3px] border-[#F06418] border-t-transparent" />
    <div className="text-center space-y-0.5">
      <p className="text-sm font-medium text-neutral-600 dark:text-neutral-300">{label}</p>
      <p className="text-[11px] text-neutral-400 dark:text-neutral-500">
        DRISHTI (दृष्टि) – Interactive Coding &amp; Learning Platform
      </p>
    </div>
  </div>
);
