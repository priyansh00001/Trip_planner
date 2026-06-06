"use client"

import { useState, useEffect, Suspense } from "react"
import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { MapPin, Mail, ArrowRight, ExternalLink, RefreshCw, CheckCircle2, AlertCircle, Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { createClient } from "@/lib/supabase/client"
import { motion } from "framer-motion"

function CheckEmailContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const email = searchParams.get("email") || ""

  const [resendCooldown, setResendCooldown] = useState(0)
  const [resending, setResending] = useState(false)
  const [checking, setChecking] = useState(false)
  const [statusMessage, setStatusMessage] = useState<{ type: "success" | "error"; text: string } | null>(null)

  useEffect(() => {
    if (resendCooldown <= 0) return
    const timer = setInterval(() => {
      setResendCooldown((prev) => prev - 1)
    }, 1000)
    return () => clearInterval(timer)
  }, [resendCooldown])

  const handleResendEmail = async () => {
    if (!email) {
      setStatusMessage({ type: "error", text: "Email address not found. Please try signing up again." })
      return
    }

    setResending(true)
    setStatusMessage(null)

    try {
      const supabase = createClient()
      const { error } = await supabase.auth.resend({
        type: "signup",
        email: email,
        options: {
          emailRedirectTo: `${window.location.origin}/auth/callback?next=/quiz`,
        },
      })

      if (error) {
        setStatusMessage({ type: "error", text: error.message })
      } else {
        setStatusMessage({ type: "success", text: "Verification link sent! Please check your inbox." })
        setResendCooldown(60)
      }
    } catch (err: any) {
      setStatusMessage({ type: "error", text: err.message || "Something went wrong." })
    } finally {
      setResending(false)
    }
  }

  const checkVerificationStatus = async () => {
    setChecking(true)
    setStatusMessage(null)

    try {
      const supabase = createClient()
      const { data: { session }, error } = await supabase.auth.refreshSession()
      
      if (error) {
        setStatusMessage({ type: "error", text: "Could not fetch verification status. Please make sure to click the email link." })
      } else if (session?.user?.email_confirmed_at) {
        setStatusMessage({ type: "success", text: "Email verified! Redirecting..." })
        setTimeout(() => {
          router.push("/quiz")
          router.refresh()
        }, 1500)
      } else {
        setStatusMessage({
          type: "error",
          text: "Verification link not clicked yet. Please click the link inside your email, then try again.",
        })
      }
    } catch (err: any) {
      setStatusMessage({ type: "error", text: err.message || "An unexpected error occurred." })
    } finally {
      setChecking(false)
    }
  }

  const containerVariants = {
    hidden: { opacity: 0 },
    show: {
      opacity: 1,
      transition: { staggerChildren: 0.1 }
    }
  } as const

  const itemVariants = {
    hidden: { opacity: 0, y: 15 },
    show: { opacity: 1, y: 0, transition: { type: "spring", stiffness: 100 } }
  } as const

  return (
    <motion.div 
      variants={containerVariants}
      initial="hidden"
      animate="show"
      className="w-full"
    >
      {/* Header / Logo */}
      <div className="text-center mb-8">
        <div className="flex items-center justify-center gap-2 mb-4">
          <MapPin className="h-6 w-6 text-[var(--gold)]" />
          <span className="font-serif text-2xl tracking-[0.1em] text-foreground">safarnama</span>
        </div>
        <h1 className="font-serif text-3xl tracking-tight mb-2">Verify your email</h1>
        <p className="text-muted-foreground/80 text-xs leading-relaxed max-w-sm mx-auto font-sans">
          We've sent a verification link to activate your account. Follow the instructions to get started.
        </p>
      </div>

      {/* Dynamic Email Badge */}
      {email && (
        <motion.div 
          variants={itemVariants} 
          className="mb-6 p-4 rounded-2xl bg-indigo-500/5 dark:bg-indigo-500/10 border border-indigo-500/10 flex items-center gap-3 font-sans"
        >
          <div className="p-2 rounded-xl bg-indigo-500/10 dark:bg-indigo-500/20 text-indigo-500">
            <Mail className="h-4 w-4" />
          </div>
          <div className="flex-1 min-w-0 text-left">
            <p className="text-[10px] uppercase tracking-wider text-muted-foreground font-bold">Sent to email address</p>
            <p className="text-sm font-bold text-foreground truncate">{email}</p>
          </div>
        </motion.div>
      )}

      {/* Status Messages */}
      {statusMessage && (
        <motion.div
          initial={{ opacity: 0, y: -10 }}
          animate={{ opacity: 1, y: 0 }}
          className={`text-xs font-sans p-4 rounded-2xl border mb-6 flex items-start gap-3 ${
            statusMessage.type === "success"
              ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-600 dark:text-emerald-400"
              : "bg-destructive/10 border-destructive/20 text-destructive"
          }`}
        >
          {statusMessage.type === "success" ? (
            <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          )}
          <p className="font-semibold leading-normal">{statusMessage.text}</p>
        </motion.div>
      )}

      {/* Steps Check list */}
      <motion.div variants={itemVariants} className="space-y-3 mb-6 font-sans">
        {[
          { step: "1", text: "Open your email inbox" },
          { step: "2", text: "Click the verification link" },
          { step: "3", text: "Create your itinerary! 🎉" },
        ].map(({ step, text }) => (
          <div 
            key={step} 
            className="flex items-center gap-4 p-3.5 rounded-2xl border border-border/50 bg-muted/10 hover:bg-muted/20 transition-all text-left"
          >
            <div className="w-6 h-6 rounded-full bg-primary/10 text-primary text-[10px] font-bold flex items-center justify-center shrink-0">
              {step}
            </div>
            <p className="text-xs font-semibold text-foreground/80 leading-normal">{text}</p>
          </div>
        ))}
      </motion.div>

      {/* Mailbox shortcuts */}
      <motion.div variants={itemVariants} className="mb-6 font-sans">
        <p className="text-[10px] font-bold text-muted-foreground/60 uppercase tracking-widest mb-3 text-left">
          Quick Inbox Shortcuts
        </p>
        <div className="grid grid-cols-3 gap-2">
          {[
            { name: "Gmail", url: "https://mail.google.com", color: "hover:border-red-500/30 hover:bg-red-500/5 hover:text-red-500" },
            { name: "Outlook", url: "https://outlook.live.com", color: "hover:border-blue-500/30 hover:bg-blue-500/5 hover:text-blue-500" },
            { name: "Yahoo", url: "https://mail.yahoo.com", color: "hover:border-purple-500/30 hover:bg-purple-500/5 hover:text-purple-500" },
          ].map((provider) => (
            <a
              key={provider.name}
              href={provider.url}
              target="_blank"
              rel="noopener noreferrer"
              className={`flex items-center justify-center gap-1 border border-border/60 rounded-full py-2 px-1.5 text-[10px] uppercase tracking-wider font-semibold transition-all ${provider.color}`}
            >
              {provider.name}
              <ExternalLink className="h-2.5 w-2.5 shrink-0 opacity-60" />
            </a>
          ))}
        </div>
      </motion.div>

      {/* Action Controls */}
      <motion.div variants={itemVariants} className="flex flex-col gap-3 font-sans">
        <button
          onClick={checkVerificationStatus}
          disabled={checking}
          className="w-full flex items-center justify-center gap-2 rounded-full py-4 text-xs font-bold uppercase tracking-[0.2em] bg-[var(--gold)] text-background hover:bg-[var(--gold)]/90 shadow-lg shadow-[var(--gold)]/10 hover:shadow-[var(--gold)]/20 transition-all cursor-pointer disabled:opacity-50"
        >
          {checking ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <RefreshCw className="h-3 w-3" />
          )}
          {checking ? "Checking status..." : "I've verified my email"}
        </button>

        <div className="flex items-center justify-between gap-4 mt-2 px-1">
          <button
            onClick={handleResendEmail}
            disabled={resending || resendCooldown > 0}
            className="text-[10px] font-bold uppercase tracking-wider text-[var(--gold)] hover:underline disabled:no-underline disabled:text-muted-foreground disabled:cursor-not-allowed flex items-center gap-1.5"
          >
            {resending && <Loader2 className="h-3 w-3 animate-spin" />}
            {resendCooldown > 0 ? `Resend in ${resendCooldown}s` : "Resend Verification Link"}
          </button>

          <Link href="/login" className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground hover:text-foreground hover:underline">
            Back to Sign in
          </Link>
        </div>
      </motion.div>
    </motion.div>
  )
}

export default function CheckEmailPage() {
  return (
    <div className="min-h-screen flex flex-col justify-center items-center py-12 px-6 relative">
      {/* Atmospheric background watermark */}
      <div className="fixed inset-0 -z-10">
        <div className="absolute inset-0 bg-[url('https://images.unsplash.com/photo-1469854523086-cc02fe5d8800?q=80&w=2000&auto=format&fit=crop')] bg-cover bg-center opacity-[0.08] dark:opacity-[0.14]" />
        <div className="absolute inset-0 bg-gradient-to-b from-background/40 via-transparent to-background" />
      </div>

      {/* Main Glassmorphic Card */}
      <div className="w-full max-w-md bg-card/75 backdrop-blur-2xl border border-border/40 rounded-[32px] p-8 md:p-12 shadow-2xl shadow-black/10">
        <Suspense fallback={
          <div className="text-center py-8 font-sans">
            <Loader2 className="h-8 w-8 animate-spin text-[var(--gold)] mx-auto mb-4" />
            <p className="text-muted-foreground text-xs font-semibold uppercase tracking-widest">Loading...</p>
          </div>
        }>
          <CheckEmailContent />
        </Suspense>
      </div>
    </div>
  )
}
