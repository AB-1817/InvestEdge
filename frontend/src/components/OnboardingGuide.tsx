import { useState, useEffect, useRef, useCallback } from "react";

interface Rect { top: number; left: number; width: number; height: number }
interface CardPos { top: number; left: number; width?: number }

export const ONBOARDING_STEPS = [
  {
    id: "welcome",
    view: "home",
    targetSelector: "[data-onboarding-nav='home']",
    badge: "GETTING STARTED",
    title: "Welcome to InvestEdge",
    description: "A research workspace for Indian equities. It supports your own analysis and is not investment advice.",
  },
  {
    id: "dashboard",
    view: "home",
    targetSelector: "[data-onboarding-nav='home']",
    badge: "Overview",
    title: "Your Market Dashboard",
    description: "See Indian equity indices and market headlines. Each figure shows its source and time, or says when data is unavailable.",
  },
  {
    id: "company",
    view: "company",
    targetSelector: "[data-onboarding-nav='company']",
    badge: "Companies",
    title: "Open a Company",
    description: "Search by name or NSE symbol for one page with the chart, indicators, fundamentals, headlines and filings. Press Ctrl+K anywhere to jump to a company.",
  },
  {
    id: "chat",
    view: "chat",
    targetSelector: "[data-onboarding-nav='chat']",
    badge: "AI assistant",
    title: "Ask Market Brain",
    description: "Ask the AI assistant questions about stocks and markets. Answers can be wrong; check them against the cited sources.",
  },
  {
    id: "backtest",
    view: "backtest",
    targetSelector: "[data-onboarding-nav='backtest']",
    badge: "Backtester",
    title: "Validate Strategies",
    description: "Test simple strategies (RSI, Golden Cross, MACD) on historical prices with flat fee and slippage assumptions. Read the limitations shown with each result.",
  },
  {
    id: "radar",
    view: "radar",
    targetSelector: "[data-onboarding-nav='radar']",
    badge: "Company filings",
    title: "Watch Company Filings",
    description: "See what listed companies have just filed with NSE: results, board meetings, buybacks, dividends. Each item links to the exchange's own document.",
  },
  {
    id: "trackrecord",
    view: "trackrecord",
    targetSelector: "[data-onboarding-nav='trackrecord']",
    badge: "Track record",
    title: "Measure Signal Performance",
    description: "Review the ledger of past signals and how they turned out against Nifty 50. Small samples are flagged.",
  },
  {
    id: "earnings",
    view: "earnings",
    targetSelector: "[data-onboarding-nav='earnings']",
    badge: "Earnings setup",
    title: "Study Earnings Reactions",
    description: "Look at how a stock's price moved after past earnings announcements. This is historical context, not a forecast.",
  },
  {
    id: "portfolio",
    view: "portfolio",
    targetSelector: "[data-onboarding-nav='portfolio']",
    badge: "Portfolio risk",
    title: "Review Portfolio Risk",
    description: "Enter your holdings to see concentration and technical readings for each. These are indicators, not recommendations.",
  },
  {
    id: "complete",
    view: "home",
    targetSelector: null,
    badge: "Tour complete",
    title: "You're Ready to Explore",
    description: "Explore the tools at your own pace. Restart this tour any time from the account menu.",
  },
];

const LOCAL_STORAGE_KEY = "investedge_onboarding_completed";

/**
 * Intelligent helper to determine if a target DOM element is an interactive control.
 * Prevents accidental tour advancement when the user clicks buttons, inputs, links, tabs, or dropdowns.
 */
const isInteractiveControl = (el: Element | null): boolean => {
  if (!el || el === document.body || el === document.documentElement) return false;

  const tag = el.tagName ? el.tagName.toLowerCase() : "";
  const htmlEl = el as HTMLElement;
  if (["button", "a", "input", "textarea", "select", "option", "label", "summary", "details"].includes(tag)) {
    return true;
  }

  const role = el.getAttribute ? el.getAttribute("role") : null;
  if (role === "button" || role === "link" || role === "tab" || role === "menuitem") {
    return true;
  }

  if (htmlEl.style && htmlEl.style.cursor === "pointer") {
    return true;
  }

  try {
    const compStyle = window.getComputedStyle(el);
    if (compStyle && compStyle.cursor === "pointer") {
      return true;
    }
  } catch { /* computed style unavailable */ }

  return el.parentElement ? isInteractiveControl(el.parentElement) : false;
};

interface Props {
  currentView: string;
  onNav: (id: string) => void | Promise<void>;
  isManualStart?: boolean;
  onManualClose?: () => void;
}

export default function OnboardingGuide({ currentView, onNav, isManualStart = false, onManualClose }: Props) {
  const [active, setActive] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);
  const [targetRect, setTargetRect] = useState<Rect | null>(null);
  const [cardPos, setCardPos] = useState<CardPos>({ top: 0, left: 0 });
  const [viewportWidth, setViewportWidth] = useState(window.innerWidth);

  const cardRef = useRef<HTMLDivElement>(null);
  const retryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Check initial first-time status or manual start trigger
  useEffect(() => {
    if (isManualStart) {
      setStepIndex(0);
      setActive(true);
      return;
    }

    const completed = localStorage.getItem(LOCAL_STORAGE_KEY) === "true";
    if (!completed) {
      setActive(true);
      setStepIndex(0);
    }
  }, [isManualStart]);

  // Expose safe dev window helper
  useEffect(() => {
    window.resetInvestEdgeOnboarding = () => {
      localStorage.removeItem(LOCAL_STORAGE_KEY);
      setStepIndex(0);
      setActive(true);
    };
    window.startInvestEdgeOnboarding = () => {
      setStepIndex(0);
      setActive(true);
    };
  }, []);

  const currentStep = ONBOARDING_STEPS[stepIndex] ?? ONBOARDING_STEPS[0]!;

  // Navigate to required view for step
  useEffect(() => {
    if (!active) return;
    if (currentStep.view && currentStep.view !== currentView) {
      onNav(currentStep.view);
    }
  }, [active, stepIndex, currentStep.view, currentView, onNav]);

  // Locate target DOM node and calculate positions
  const updateTargetAndCardPosition = useCallback(() => {
    if (!active) return;

    const selector = currentStep.targetSelector;
    if (!selector) {
      // Step 10 complete step has no target
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      setTargetRect(null);
      setCardPos({
        top: Math.max(20, vh / 2 - 110),
        left: Math.max(16, vw / 2 - 180),
        width: Math.min(360, vw - 32),
      });
      return;
    }

    let attempts = 0;

    const findNode = () => {
      // A screen inside a closed menu has no size; point at the menu button that holds it instead.
      const visible = (e: Element | null) => !!e && e.getBoundingClientRect().width > 0;
      const navId = /data-onboarding-nav='([^']+)'/.exec(selector)?.[1];
      const el =
        Array.from(document.querySelectorAll(selector)).find(visible) ||
        (navId ? Array.from(document.querySelectorAll(`[data-onboarding-holds~='${navId}']`)).find(visible) : undefined) ||
        document.querySelector("[data-onboarding-nav='home']");
      if (el) {
        // Scroll into view if needed
        try {
          el.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
        } catch (err) {
          el.scrollIntoView();
        }

        const rect = el.getBoundingClientRect();
        setTargetRect({
          top: rect.top,
          left: rect.left,
          width: rect.width,
          height: rect.height,
        });

        // Compute floating card position
        const vw = window.innerWidth;
        const vh = window.innerHeight;
        setViewportWidth(vw);

        const cardW = Math.min(360, vw - 32);
        const cardH = 220;

        if (vw < 768) {
          // Mobile placement
          setCardPos({
            top: Math.max(16, vh - cardH - 24),
            left: 16,
            width: cardW,
          });
        } else {
          // Desktop positioning (Right -> Left -> Below -> Above)
          let top = rect.top + (rect.height - cardH) / 2;
          let left = rect.right + 16;

          // If clipping right, place left
          if (left + cardW > vw - 16) {
            left = rect.left - cardW - 16;
          }
          // If clipping left, place below
          if (left < 16) {
            left = rect.left + (rect.width - cardW) / 2;
            top = rect.bottom + 16;
          }
          // If clipping bottom, place above
          if (top + cardH > vh - 16) {
            top = rect.top - cardH - 16;
          }

          // Clamp within safe viewport padding
          left = Math.max(16, Math.min(left, vw - cardW - 16));
          top = Math.max(16, Math.min(top, vh - cardH - 16));

          setCardPos({ top, left, width: cardW });
        }
      } else if (attempts < 8) {
        attempts++;
        retryTimerRef.current = setTimeout(findNode, 80);
      } else {
        // Fallback to centered card if target not found
        const vw = window.innerWidth;
        const vh = window.innerHeight;
        setTargetRect(null);
        setCardPos({
          top: Math.max(20, vh / 2 - 110),
          left: Math.max(16, vw / 2 - 180),
          width: Math.min(360, vw - 32),
        });
      }
    };

    findNode();

    return () => {
      if (retryTimerRef.current) clearTimeout(retryTimerRef.current);
    };
  }, [active, stepIndex, currentStep]);

  useEffect(() => {
    updateTargetAndCardPosition();

    const handleResizeOrScroll = () => {
      updateTargetAndCardPosition();
    };

    window.addEventListener("resize", handleResizeOrScroll);
    window.addEventListener("scroll", handleResizeOrScroll, true);

    return () => {
      window.removeEventListener("resize", handleResizeOrScroll);
      window.removeEventListener("scroll", handleResizeOrScroll, true);
    };
  }, [updateTargetAndCardPosition]);

  const dismiss = useCallback(() => {
    setActive(false);
    localStorage.setItem(LOCAL_STORAGE_KEY, "true");
    if (onManualClose) onManualClose();
  }, [onManualClose]);

  const nextStep = useCallback(() => {
    if (stepIndex < ONBOARDING_STEPS.length - 1) {
      setStepIndex((prev) => prev + 1);
    } else {
      dismiss();
    }
  }, [stepIndex, dismiss]);

  const prevStep = useCallback(() => {
    if (stepIndex > 0) {
      setStepIndex((prev) => prev - 1);
    }
  }, [stepIndex]);

  // Click-anywhere progression listener with intelligent interactive control exclusion
  useEffect(() => {
    if (!active) return;

    const handleGlobalClick = (e: MouseEvent) => {
      // 1. Exclude clicks inside the onboarding guide card itself
      if (cardRef.current && cardRef.current.contains(e.target as Node)) {
        return;
      }

      // 2. Exclude clicks on actual application controls (buttons, links, inputs, tabs, dropdowns, etc.)
      if (isInteractiveControl(e.target as Element)) {
        return;
      }

      // 3. Otherwise (clicking empty page space / layout background) -> advance tour
      nextStep();
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        dismiss();
      }
    };

    window.addEventListener("click", handleGlobalClick, true);
    window.addEventListener("keydown", handleKeyDown);

    return () => {
      window.removeEventListener("click", handleGlobalClick, true);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [active, nextStep, dismiss]);

  if (!active) return null;

  const isLast = stepIndex === ONBOARDING_STEPS.length - 1;

  return (
    <>
      {/* Soft Backdrop - Non-blocking overlay */}
      <div
        style={{
          position: "fixed",
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: "rgba(15, 23, 42, 0.45)",
          zIndex: 9990,
          pointerEvents: "none",
          transition: "opacity 0.3s ease",
        }}
      />

      {/* Spotlight Ring wrapping ONLY the active sidebar nav option */}
      {targetRect && (
        <div
          style={{
            position: "fixed",
            top: targetRect.top - 2,
            left: targetRect.left - 2,
            width: targetRect.width + 4,
            height: targetRect.height + 4,
            borderRadius: 10,
            border: "2px solid var(--primary)",
            boxShadow: "0 0 0 3px var(--primary-soft), 0 0 0 1px var(--primary)",
            zIndex: 9995,
            pointerEvents: "none",
            transition: "all 0.25s cubic-bezier(0.16, 1, 0.3, 1)",
          }}
        />
      )}

      {/* Floating Onboarding Card */}
      <div
        ref={cardRef}
        style={{
          position: "fixed",
          top: cardPos.top,
          left: cardPos.left,
          width: cardPos.width,
          zIndex: 9999,
          background: "var(--bg-elevated)",
          border: "1px solid var(--border)",
          borderRadius: 14,
          boxShadow: "0 16px 40px rgba(0, 0, 0, 0.22), 0 4px 12px rgba(0, 0, 0, 0.08)",
          padding: "18px 20px",
          color: "var(--text-primary)",
          fontFamily: "var(--font-sans)",
          transition: "top 0.25s cubic-bezier(0.16, 1, 0.3, 1), left 0.25s cubic-bezier(0.16, 1, 0.3, 1)",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Card Header Tag Row */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            marginBottom: 12,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span
              style={{
                fontSize: 10,
                fontWeight: 700,
                color: "var(--primary)",
                background: "var(--primary-soft)",
                padding: "3px 8px",
                borderRadius: 4,
                fontFamily: "var(--font-mono)",
              }}
            >
              {currentStep.badge}
            </span>
            <span
              style={{
                fontSize: 11,
                fontWeight: 600,
                color: "var(--text-muted)",
                fontFamily: "var(--font-mono)",
              }}
            >
              {stepIndex + 1} / {ONBOARDING_STEPS.length}
            </span>
          </div>

          <button
            onClick={dismiss}
            aria-label="Close onboarding guide"
            style={{
              width: 24,
              height: 24,
              borderRadius: "50%",
              background: "var(--bg-surface)",
              border: "1px solid var(--border)",
              color: "var(--text-secondary)",
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              padding: 0,
              transition: "all 0.15s ease",
            }}
          >
            <svg
              width="12"
              height="12"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        {/* Step Title */}
        <h3
          style={{
            fontSize: 15,
            fontWeight: 700,
            color: "var(--text-primary)",
            marginBottom: 6,
            letterSpacing: "-0.01em",
          }}
        >
          {currentStep.title}
        </h3>

        {/* Step Description */}
        <p
          style={{
            fontSize: 12.5,
            color: "var(--text-secondary)",
            lineHeight: 1.55,
            marginBottom: 16,
          }}
        >
          {currentStep.description}
        </p>

        {/* Bottom Actions Row */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            borderTop: "1px solid var(--border)",
            paddingTop: 12,
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 6,
              fontSize: 11,
              color: "var(--text-muted)",
            }}
          >
            <span
              style={{
                width: 6,
                height: 6,
                borderRadius: "50%",
                background: "var(--primary)",
                display: "inline-block",
              }}
            />
            {viewportWidth >= 768 ? "Click empty space to advance" : "Tap empty space to advance"}
          </div>

          <div style={{ display: "flex", gap: 8 }}>
            {stepIndex > 0 && (
              <button
                onClick={prevStep}
                style={{
                  padding: "5px 12px",
                  borderRadius: 6,
                  border: "1px solid var(--border)",
                  background: "var(--bg-surface)",
                  color: "var(--text-secondary)",
                  fontSize: 12,
                  fontWeight: 500,
                  cursor: "pointer",
                }}
              >
                Back
              </button>
            )}

            <button
              onClick={nextStep}
              style={{
                padding: "5px 14px",
                borderRadius: 6,
                border: "none",
                background: "var(--primary)",
                color: "#ffffff",
                fontSize: 12,
                fontWeight: 600,
                cursor: "pointer",
                boxShadow: "none",
              }}
            >
              {isLast ? "Got it!" : "Next"}
            </button>
          </div>
        </div>
      </div>
    </>
  );
}
