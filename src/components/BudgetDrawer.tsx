"use client"

import { useState, useMemo } from "react"
import { motion, AnimatePresence } from "framer-motion"
import { Wallet, X, Plus, Receipt, ArrowRight, UserPlus, Trash2, IndianRupee, CheckCircle2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"

interface BudgetDrawerProps {
  isOpen: boolean
  onClose: () => void
  plan: any
  onPlanUpdate: (updatedPlan: any) => Promise<void>
}

// Ensure default structure
function getBudgetData(plan: any) {
  return plan.budgetData || { participants: ["Me"], expenses: [] }
}

export default function BudgetDrawer({ isOpen, onClose, plan, onPlanUpdate }: BudgetDrawerProps) {
  const [activeTab, setActiveTab] = useState<"overview" | "expenses" | "settle">("overview")
  
  const budgetData = getBudgetData(plan)
  
  // State for adding participant
  const [newParticipant, setNewParticipant] = useState("")
  
  // State for new expense form
  const [showExpenseForm, setShowExpenseForm] = useState(false)
  const [expDesc, setExpDesc] = useState("")
  const [expAmount, setExpAmount] = useState("")
  const [expPaidBy, setExpPaidBy] = useState(budgetData.participants[0] || "Me")
  const [expSplitAmong, setExpSplitAmong] = useState<string[]>(budgetData.participants)

  // -- COMPUTATIONS --
  
  const totalSpent = useMemo(() => {
    return budgetData.expenses.reduce((sum: number, exp: any) => sum + exp.amount, 0)
  }, [budgetData])

  const settlements = useMemo(() => {
    if (!budgetData || !budgetData.participants || budgetData.participants.length === 0) return []
    
    // 1. Calculate net balances
    const balances: Record<string, number> = {}
    budgetData.participants.forEach((p: string) => balances[p] = 0)
    
    budgetData.expenses.forEach((exp: any) => {
      // Safety check in case a participant was removed but still exists in an old expense
      if (balances[exp.paidBy] === undefined) balances[exp.paidBy] = 0
      balances[exp.paidBy] += exp.amount
      
      const splitAmount = exp.amount / exp.splitAmong.length
      exp.splitAmong.forEach((p: string) => {
        if (balances[p] === undefined) balances[p] = 0
        balances[p] -= splitAmount
      })
    })

    // 2. Separate into debtors (-) and creditors (+)
    const debtors = Object.keys(balances)
      .filter(p => balances[p] < -0.01)
      .map(p => ({ name: p, amount: -balances[p] }))
      .sort((a,b) => b.amount - a.amount)
      
    const creditors = Object.keys(balances)
      .filter(p => balances[p] > 0.01)
      .map(p => ({ name: p, amount: balances[p] }))
      .sort((a,b) => b.amount - a.amount)

    // 3. Match them up
    const results = []
    let i = 0
    let j = 0
    
    while (i < debtors.length && j < creditors.length) {
      const debtor = debtors[i]
      const creditor = creditors[j]
      
      const amount = Math.min(debtor.amount, creditor.amount)
      
      results.push({ from: debtor.name, to: creditor.name, amount })
      
      debtor.amount -= amount
      creditor.amount -= amount
      
      if (debtor.amount < 0.01) i++
      if (creditor.amount < 0.01) j++
    }
    
    return results
  }, [budgetData])

  // -- ACTIONS --

  const saveBudgetData = async (newData: any) => {
    await onPlanUpdate({
      ...plan,
      budgetData: newData
    })
  }

  const handleAddParticipant = () => {
    if (!newParticipant.trim()) return
    if (budgetData.participants.includes(newParticipant.trim())) return
    
    const newName = newParticipant.trim()
    const newData = {
      ...budgetData,
      participants: [...budgetData.participants, newName]
    }
    saveBudgetData(newData)
    setNewParticipant("")
    // Auto-select them in the new expense form
    setExpSplitAmong([...expSplitAmong, newName])
  }

  const handleAddExpense = () => {
    if (!expDesc || !expAmount || isNaN(Number(expAmount)) || expSplitAmong.length === 0) return
    
    const newExpense = {
      id: Math.random().toString(36).substr(2, 9),
      description: expDesc,
      amount: Number(expAmount),
      paidBy: expPaidBy,
      splitAmong: expSplitAmong,
      date: new Date().toISOString()
    }
    
    const newData = {
      ...budgetData,
      expenses: [...budgetData.expenses, newExpense]
    }
    
    saveBudgetData(newData)
    setShowExpenseForm(false)
    setExpDesc("")
    setExpAmount("")
  }

  const handleDeleteExpense = (id: string) => {
    const newData = {
      ...budgetData,
      expenses: budgetData.expenses.filter((e: any) => e.id !== id)
    }
    saveBudgetData(newData)
  }

  const toggleSplitter = (name: string) => {
    if (expSplitAmong.includes(name)) {
      setExpSplitAmong(expSplitAmong.filter(n => n !== name))
    } else {
      setExpSplitAmong([...expSplitAmong, name])
    }
  }

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/40 z-[9998] backdrop-blur-[3px] no-print"
          />

          {/* Drawer */}
          <motion.div
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "spring", damping: 28, stiffness: 220 }}
            className="fixed right-0 top-0 bottom-0 w-full sm:w-[450px] bg-card/95 backdrop-blur-md border-l border-[var(--gold)]/20 shadow-2xl z-[9999] flex flex-col no-print"
          >
            {/* Header */}
            <div className="p-6 border-b border-[var(--gold)]/10 bg-card/50">
              <div className="flex items-center justify-between mb-4 font-sans">
                <div className="flex items-center gap-3">
                  <div className="p-2.5 bg-[var(--gold)]/10 rounded-xl text-[var(--gold)]">
                    <Wallet className="h-5 w-5" />
                  </div>
                  <div>
                    <h3 className="font-serif font-bold leading-tight text-xl tracking-wide text-foreground">Trip Budget</h3>
                    <p className="text-[10px] uppercase tracking-[0.15em] text-muted-foreground font-bold mt-0.5">Track & split costs</p>
                  </div>
                </div>
                <button onClick={onClose} className="p-2 rounded-full hover:bg-foreground/5 transition-colors text-muted-foreground hover:text-foreground cursor-pointer">
                  <X className="h-4 w-4" />
                </button>
              </div>

              {/* Tabs */}
              <div className="flex bg-foreground/5 p-1 rounded-full border border-border/50">
                <button
                  onClick={() => setActiveTab("overview")}
                  className={`flex-1 py-2 text-[10px] uppercase tracking-[0.2em] font-bold rounded-full transition-all cursor-pointer ${
                    activeTab === "overview"
                      ? "bg-foreground text-background shadow-md"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  Overview
                </button>
                <button
                  onClick={() => setActiveTab("expenses")}
                  className={`flex-1 py-2 text-[10px] uppercase tracking-[0.2em] font-bold rounded-full transition-all cursor-pointer ${
                    activeTab === "expenses"
                      ? "bg-foreground text-background shadow-md"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  Expenses
                </button>
                <button
                  onClick={() => setActiveTab("settle")}
                  className={`flex-1 py-2 text-[10px] uppercase tracking-[0.2em] font-bold rounded-full transition-all cursor-pointer ${
                    activeTab === "settle"
                      ? "bg-foreground text-background shadow-md"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  Settle Up
                </button>
              </div>
            </div>

            {/* Content Area */}
            <div className="flex-1 overflow-y-auto p-6">
              
              {/* TAB: OVERVIEW */}
              {activeTab === "overview" && (() => {
                // Parse the base budget from strings like "₹25,000" or "25000"
                const cleanBudgetStr = plan.estimatedCost?.replace(/,/g, '') || ""
                const baseBudgetMatch = cleanBudgetStr.match(/\d+/)
                const baseBudget = baseBudgetMatch ? parseInt(baseBudgetMatch[0], 10) : 0
                const numPeople = budgetData.participants.length
                const groupBudget = baseBudget * numPeople

                return (
                  <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="space-y-8">
                    {/* Summary Card */}
                    <div className="bg-gradient-to-br from-[var(--gold)]/5 to-[var(--gold)]/15 border border-[var(--gold)]/20 rounded-3xl p-6 text-center relative overflow-hidden shadow-sm">
                      {/* Decorative ambient glow inside summary card */}
                      <div className="absolute -top-10 -right-10 w-24 h-24 bg-[var(--gold)]/10 rounded-full blur-xl pointer-events-none" />
                      <div className="absolute -bottom-10 -left-10 w-24 h-24 bg-[var(--gold)]/10 rounded-full blur-xl pointer-events-none" />

                      <p className="text-[10px] font-bold text-[var(--gold)] uppercase tracking-[0.25em] mb-2 relative z-10">Total Group Spend</p>
                      <p className="text-4xl font-serif font-bold mb-4 relative z-10 text-foreground">₹{totalSpent.toLocaleString('en-IN')}</p>
                      
                      {baseBudget > 0 && (
                        <div className="bg-card/60 backdrop-blur-sm rounded-2xl p-3 mx-auto max-w-[280px] relative z-10 border border-[var(--gold)]/10">
                          <p className="text-xs text-muted-foreground font-medium">
                            Group Budget: <strong className="text-foreground font-semibold">₹{groupBudget.toLocaleString('en-IN')}</strong>
                          </p>
                          <p className="text-[9px] uppercase tracking-wider text-muted-foreground/60 mt-0.5">
                            (₹{baseBudget.toLocaleString('en-IN')} × {numPeople} people)
                          </p>
                        </div>
                      )}
                    </div>

                    {/* Participants */}
                    <div className="space-y-4">
                      <h4 className="font-serif text-base font-bold flex items-center text-foreground">
                        <UserPlus className="h-4 w-4 mr-2 text-[var(--gold)]" /> Group Members
                      </h4>
                      
                      <div className="flex flex-wrap gap-2 mb-2">
                        {budgetData.participants.map((p: string) => (
                          <div 
                            key={p} 
                            className="px-3.5 py-2 bg-[var(--gold)]/5 hover:bg-[var(--gold)]/10 transition-colors text-xs font-semibold rounded-full border border-[var(--gold)]/15 text-[var(--gold)] flex items-center gap-1.5 shadow-sm"
                          >
                            <span className="w-1.5 h-1.5 rounded-full bg-[var(--gold)]" />
                            {p}
                          </div>
                        ))}
                      </div>
                      
                      <div className="flex gap-2">
                        <Input 
                          placeholder="Add person (e.g. Rahul)" 
                          value={newParticipant}
                          onChange={(e) => setNewParticipant(e.target.value)}
                          onKeyDown={(e) => e.key === 'Enter' && handleAddParticipant()}
                          className="rounded-full border-[var(--gold)]/20 focus-visible:ring-[var(--gold)]/20 focus-visible:border-[var(--gold)]"
                        />
                        <Button onClick={handleAddParticipant} variant="outline" className="rounded-full border-[var(--gold)]/30 hover:bg-[var(--gold)] hover:text-background text-[var(--gold)] transition-all font-bold uppercase tracking-wider text-[9px] px-5 py-2">
                          Add
                        </Button>
                      </div>
                    </div>
                  </motion.div>
                )
              })()}

              {/* TAB: EXPENSES */}
              {activeTab === "expenses" && (
                <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                  {!showExpenseForm ? (
                    <>
                      <Button onClick={() => setShowExpenseForm(true)} className="w-full rounded-full mb-6 py-6 border-dashed border border-[var(--gold)]/35 bg-[var(--gold)]/5 text-[var(--gold)] hover:bg-[var(--gold)]/10 font-bold uppercase tracking-wider text-[10px] transition-all cursor-pointer" variant="outline">
                        <Plus className="h-4 w-4 mr-2" /> Add New Expense
                      </Button>

                      {budgetData.expenses.length === 0 ? (
                        <div className="text-center py-12 text-muted-foreground flex flex-col items-center font-sans">
                          <Receipt className="h-10 w-10 mb-3 opacity-20 text-[var(--gold)]" />
                          <p className="text-xs">No expenses logged yet.</p>
                        </div>
                      ) : (
                        <div className="space-y-3">
                          {budgetData.expenses.slice().reverse().map((exp: any) => (
                            <div key={exp.id} className="p-4 rounded-2xl border border-[var(--gold)]/15 bg-card/50 hover:bg-card hover:border-[var(--gold)]/30 transition-all flex justify-between items-center group shadow-sm">
                              <div>
                                <h4 className="font-serif font-bold text-sm leading-tight text-foreground">{exp.description}</h4>
                                <p className="text-[10px] text-muted-foreground mt-1 font-sans">Paid by <strong className="text-foreground">{exp.paidBy}</strong> · split with {exp.splitAmong.length} {exp.splitAmong.length === 1 ? 'person' : 'people'}</p>
                              </div>
                              <div className="flex items-center gap-3.5">
                                <span className="font-serif font-bold text-base text-foreground">₹{exp.amount.toLocaleString('en-IN')}</span>
                                <button onClick={() => handleDeleteExpense(exp.id)} className="text-muted-foreground hover:text-destructive cursor-pointer opacity-0 group-hover:opacity-100 transition-all hover:scale-105 duration-200">
                                  <Trash2 className="h-3.5 w-3.5" />
                                </button>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </>
                  ) : (
                    // Add Expense Form
                    <div className="space-y-5 bg-card/60 backdrop-blur-sm p-6 rounded-3xl border border-[var(--gold)]/20 shadow-lg font-sans">
                      <h4 className="font-serif font-bold text-lg mb-2 text-foreground">New Expense</h4>
                      
                      <div className="space-y-1">
                        <label className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground block">Description</label>
                        <Input placeholder="e.g. Dinner at Tito's" value={expDesc} onChange={(e) => setExpDesc(e.target.value)} className="rounded-xl border-[var(--gold)]/20 focus-visible:ring-[var(--gold)]/20 focus-visible:border-[var(--gold)]" />
                      </div>
                      
                      <div className="space-y-1">
                        <label className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground block">Amount (₹)</label>
                        <Input type="number" placeholder="0" value={expAmount} onChange={(e) => setExpAmount(e.target.value)} className="rounded-xl border-[var(--gold)]/20 focus-visible:ring-[var(--gold)]/20 focus-visible:border-[var(--gold)]" />
                      </div>

                      <div className="space-y-2">
                        <label className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground block">Who Paid?</label>
                        <div className="flex flex-wrap gap-2">
                          {budgetData.participants.map((p: string) => (
                            <button
                              key={p}
                              type="button"
                              onClick={() => setExpPaidBy(p)}
                              className={`px-4 py-2 text-xs rounded-full font-bold uppercase tracking-wider transition-all cursor-pointer ${
                                expPaidBy === p 
                                  ? 'bg-[var(--gold)] text-background shadow-md' 
                                  : 'bg-background border border-border/70 hover:bg-muted text-muted-foreground hover:text-foreground'
                              }`}
                            >
                              {p}
                            </button>
                          ))}
                        </div>
                      </div>

                      <div className="space-y-2">
                        <label className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground block">Split Among</label>
                        <div className="flex flex-wrap gap-2">
                          {budgetData.participants.map((p: string) => {
                            const isSelected = expSplitAmong.includes(p)
                            return (
                              <button
                                key={p}
                                type="button"
                                onClick={() => toggleSplitter(p)}
                                className={`px-4 py-2 text-xs rounded-full font-bold uppercase tracking-wider transition-all cursor-pointer border ${
                                  isSelected 
                                    ? 'bg-foreground text-background border-foreground shadow-md' 
                                    : 'bg-background border-border/70 hover:bg-muted text-muted-foreground/60 opacity-60 hover:opacity-100'
                                }`}
                              >
                                {p}
                              </button>
                            )
                          })}
                        </div>
                      </div>

                      <div className="flex gap-3 pt-4">
                        <Button className="flex-1 rounded-full bg-foreground text-background hover:bg-foreground/90 font-bold uppercase tracking-wider text-[10px] py-6 cursor-pointer" onClick={handleAddExpense}>
                          Save Expense
                        </Button>
                        <Button variant="outline" className="rounded-full border border-border/80 hover:bg-foreground/5 text-muted-foreground hover:text-foreground font-bold uppercase tracking-wider text-[10px] py-6 cursor-pointer" onClick={() => setShowExpenseForm(false)}>
                          Cancel
                        </Button>
                      </div>
                    </div>
                  )}
                </motion.div>
              )}

              {/* TAB: SETTLE UP */}
              {activeTab === "settle" && (
                <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="space-y-6">
                  <div className="p-4 bg-[var(--gold)]/5 border border-[var(--gold)]/15 rounded-2xl text-[11px] text-muted-foreground leading-relaxed font-sans">
                    This shows exactly who needs to pay whom to settle all debts. It automatically minimizes the total number of transactions.
                  </div>

                  {settlements.length === 0 ? (
                    <div className="text-center py-12 text-muted-foreground flex flex-col items-center">
                      <div className="h-12 w-12 rounded-full bg-[var(--gold)]/10 flex items-center justify-center mb-4 border border-[var(--gold)]/20">
                        <CheckCircle2 className="h-6 w-6 text-[var(--gold)]" />
                      </div>
                      <p className="font-serif font-bold text-foreground text-lg">You're all settled up!</p>
                      <p className="text-xs text-muted-foreground mt-1 font-sans">No outstanding balances.</p>
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {settlements.map((s, i) => (
                        <div key={i} className="flex items-center justify-between p-4 bg-card/45 border border-[var(--gold)]/15 rounded-2xl shadow-sm hover:border-[var(--gold)]/35 transition-all">
                          <div className="flex items-center gap-3 font-sans">
                            <span className="font-bold text-foreground text-xs uppercase tracking-wider bg-foreground/5 border px-2.5 py-1.5 rounded-full">{s.from}</span>
                            <ArrowRight className="h-3.5 w-3.5 text-[var(--gold)] shrink-0" />
                            <span className="font-bold text-[var(--gold)] text-xs uppercase tracking-wider bg-[var(--gold)]/10 border border-[var(--gold)]/20 px-2.5 py-1.5 rounded-full">{s.to}</span>
                          </div>
                          <div className="font-serif font-bold text-lg text-foreground">
                            ₹{Math.round(s.amount).toLocaleString('en-IN')}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </motion.div>
              )}

            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  )
}
