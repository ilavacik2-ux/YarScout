import { useEffect, useRef } from 'react';
import { MotionConfig } from 'motion/react';
import { VIDEO_URL } from './components/Primitives';
import { Navbar } from './components/Navbar';
import { Hero } from './components/Hero';
import { RadarMockup } from './components/RadarMockup';
import { FeatureTriage } from './components/FeatureTriage';
import { Testimonials } from './components/Testimonials';
import { Pricing } from './components/Pricing';
import { FinalCTA } from './components/FinalCTA';

export function App() {
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    const el = videoRef.current;
    if (!el) return;

    const ensurePlaying = () => {
      if (document.hidden) return;
      el.muted = true;
      if (el.paused) {
        const p = el.play();
        if (p && typeof p.catch === 'function') p.catch(() => {});
      }
    };

    ensurePlaying();
    el.addEventListener('canplay', ensurePlaying);
    document.addEventListener('visibilitychange', ensurePlaying);
    window.addEventListener('focus', ensurePlaying);

    return () => {
      el.removeEventListener('canplay', ensurePlaying);
      document.removeEventListener('visibilitychange', ensurePlaying);
      window.removeEventListener('focus', ensurePlaying);
    };
  }, []);

  return (
    <MotionConfig reducedMotion="user">
      <div className="relative min-h-screen overflow-x-hidden bg-[#0c0c0c] text-white selection:bg-brand/30">
        {/* Global SVG noise filter for shiny headline */}
        <svg
          className="fixed w-0 h-0 pointer-events-none"
          aria-hidden="true"
          focusable="false"
        >
          <defs>
            <filter id="c3-noise">
              <feTurbulence
                type="fractalNoise"
                baseFrequency="0.9"
                numOctaves="2"
                stitchTiles="stitch"
              />
              <feColorMatrix
                type="matrix"
                values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 0.35 0"
              />
              <feComposite in2="SourceGraphic" operator="in" result="noise" />
              <feBlend in="SourceGraphic" in2="noise" mode="multiply" />
            </filter>
          </defs>
        </svg>

        {/* Global fixed background video + ambient fallback glow */}
        <div className="fixed inset-0 z-0 pointer-events-none will-change-transform" aria-hidden="true">
          <div
            className="absolute inset-0"
            style={{
              background:
                'radial-gradient(900px circle at 62% 38%, rgba(0, 210, 255, 0.24), transparent 55%), radial-gradient(750px circle at 35% 65%, rgba(11, 37, 81, 0.55), transparent 60%)',
            }}
          />
          <video
            ref={videoRef}
            autoPlay
            loop
            muted
            playsInline
            preload="auto"
            className="relative w-full h-full object-cover pointer-events-none"
            src={VIDEO_URL}
          />
          <div className="absolute inset-0 bg-gradient-to-b from-[#0c0c0c]/55 via-[#0c0c0c]/15 to-[#0c0c0c]/85" />
        </div>

        {/* Foreground content */}
        <Navbar />
        <main>
          <Hero />
          <RadarMockup />
          <FeatureTriage />
          <Pricing />
          <Testimonials />
          <FinalCTA />
        </main>
      </div>
    </MotionConfig>
  );
}

export default App;
