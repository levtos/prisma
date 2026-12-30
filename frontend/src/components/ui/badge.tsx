import { TriangleAlert } from 'lucide-react';
import { cva, type VariantProps } from 'class-variance-authority';
import type { HTMLAttributes } from 'react';
import { cn } from '@/lib/utils';

const badge = cva(
  'inline-flex items-center gap-1 rounded-md px-[9px] py-1 text-sm leading-5 whitespace-nowrap',
  {
    variants: {
      tone: {
        neutral: 'bg-raised text-muted',
        accent: 'bg-soft text-fg',
        ok: 'bg-ok/10 text-ok',
        warn: 'bg-warn/10 text-warn',
        bad: 'bg-bad/10 text-bad',
        info: 'bg-info/10 text-info',
      },
    },
    defaultVariants: { tone: 'neutral' },
  },
);

export type Tone = NonNullable<VariantProps<typeof badge>['tone']>;

export function Badge({ className, tone, children, ...props }: HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badge>) {
  return <span className={cn(badge({ tone }), className)} {...props}>{tone === 'warn' && <TriangleAlert size={16} aria-hidden="true" />}{children}</span>;
}
