import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-[13px] font-medium transition-colors disabled:pointer-events-none disabled:opacity-50 focus-visible:outline-none",
  {
    variants: {
      variant: {
        primary: "bg-signal/90 text-obsidian-950 hover:bg-signal shadow-[0_0_0_1px_rgba(55,217,208,0.4)]",
        secondary: "bg-obsidian-800 text-[color:var(--wc-text-primary)] border border-hairline hover:bg-obsidian-700",
        ghost: "text-secondary hover:text-[color:var(--wc-text-primary)] hover:bg-obsidian-800/70",
        danger: "bg-[color:var(--semantic-critical)]/90 text-obsidian-950 hover:bg-[color:var(--semantic-critical)]",
        outline: "border border-hairline text-[color:var(--wc-text-primary)] hover:bg-obsidian-800/60",
      },
      size: {
        sm: "h-7 px-2.5",
        md: "h-9 px-3.5",
        lg: "h-10 px-5",
        icon: "h-8 w-8",
      },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, asChild = false, ...props }, ref) => {
  const Comp = asChild ? Slot : "button";
  return <Comp ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
});
Button.displayName = "Button";

export { buttonVariants };
