# CLAUDE.md — Loop 2: Rules Watcher

> **Location**: `loops/rules_watcher/`
> **Purpose**: 6-hour firm rule scraping → diff detection → auto-resimulate → rank firms by ROI

---

## 🎯 LOOP OVERVIEW

**Schedule**: Every 6 hours (00:00, 06:00, 12:00, 18:00 UTC)
**Output**: Rule change alerts, updated `config/firms.yaml`, firm ROI rankings

### Three Functions
1. **Scrape Firm Rules** — Check all 71+ firms for rule changes
2. **Diff Detection** — Compare scraped rules vs `config/firms.yaml`
3. **Auto-Resimulate** — Re-run prop simulator for affected strategies
4. **Rank Firms** — Update firm ROI rankings by edge ratio

---

## 🔧 KEY FILES (Planned)

| File | Purpose |
|------|---------|
| `watcher.py` | Main entry point — orchestrates the watch cycle |
| `scraper/` | Firm-specific scrapers |
| `scraper/base.py` | Base scraper class |
| `scraper/ftmo.py` | FTMO scraper |
| `scraper/myforexfunds.py` | MyForexFunds scraper |
| `scraper/fundednext.py` | FundedNext scraper |
| `...` | One per firm |
| `diff.py` | Compare scraped vs stored rules |
| `resimulate.py` | Re-run prop simulator for affected strategies |
| `ranking.py` | Compute firm ROI rankings |
| `notifier.py` | Send alerts (email, Discord, file) |

---

## 🌐 SCRAPING ARCHITECTURE

### Base Scraper
```python
class FirmScraper:
    firm_name: str
    base_url: str
    
    def scrape_programs(self) -> list[ProgramRules]:
        """Return list of programs with all rules."""
        ...
    
    def parse_phase_rules(self, html) -> PhaseRules:
        """Extract phase_1, phase_2 rules from page."""
        ...
    
    def parse_funded_rules(self, html) -> FundedRules:
        """Extract funded account rules."""
        ...
    
    def parse_restrictions(self, html) -> Restrictions:
        """Extract bot/EA allowances, news filter, etc."""
        ...
```

### ProgramRules Output (matches config/firms.yaml)
```python
@dataclass
class ProgramRules:
    name: str
    fee: float
    phase_1: PhaseRules
    phase_2: PhaseRules
    funded: FundedRules
    restrictions: Restrictions
```

---

## 🔄 DIFF DETECTION

Compare scraped `ProgramRules` vs `config/firms.yaml`:

```python
def detect_changes(old: FirmConfig, new: FirmConfig) -> list[RuleChange]:
    changes = []
    
    # Fee changes
    if old.fee != new.fee:
        changes.append(RuleChange("fee", old.fee, new.fee, severity="HIGH"))
    
    # Phase target/DD changes
    for phase in ["phase_1", "phase_2"]:
        for field in ["target_pct", "max_dd_pct", "daily_dd_pct", "min_days"]:
            old_val = getattr(getattr(old, phase), field)
            new_val = getattr(getattr(new, phase), field)
            if old_val != new_val:
                changes.append(RuleChange(f"{phase}.{field}", old_val, new_val, severity="HIGH"))
    
    # Funded rules
    for field in ["profit_split", "scaling_plan", "max_allocation", "consistency_rule"]:
        old_val = getattr(old.funded, field)
        new_val = getattr(new.funded, field)
        if old_val != new_val:
            changes.append(RuleChange(f"funded.{field}", old_val, new_val, severity="MEDIUM"))
    
    # Restrictions
    for field in ["allow_bots", "allow_ea", "news_filter", "weekend_hold"]:
        old_val = getattr(old.restrictions, field)
        new_val = getattr(new.restrictions, field)
        if old_val != new_val:
            changes.append(RuleChange(f"restrictions.{field}", old_val, new_val, severity="CRITICAL"))
    
    return changes
```

---

## 🔁 AUTO-RESIMULATE

For each affected firm program:
1. Load all strategies deployed on that firm
2. Re-run `prop_simulator.run()` with new rules
3. Compare EV/ticket before vs after
4. If EV drops significantly → alert for strategy review

```python
def resimulate_affected(changes: list[RuleChange]):
    affected_firms = set(c.firm for c in changes)
    
    for firm in affected_firms:
        strategies = get_strategies_on_firm(firm)
        for strat in strategies:
            old_result = load_cached_sim_result(strat, firm)
            new_result = run(strat.trades, firm.new_rules)
            
            ev_delta = new_result.ev_per_ticket - old_result.ev_per_ticket
            if ev_delta < -50:  # Significant drop
                alert(f"{strat} on {firm}: EV dropped ${ev_delta:.0f}/ticket")
```

---

## 📊 FIRM RANKING

Compute and update firm rankings by **Edge Ratio** (Strategy EV / Coin-flip EV):

```python
def rank_firms(strategies: dict[str, TradeList]) -> pd.DataFrame:
    rankings = []
    
    for firm_name, programs in all_firms.items():
        for program in programs:
            baseline = coin_flip_baseline(program)
            
            # Test top 5 strategies on this firm
            best_edge = 0
            for strat_name, trades in strategies.items():
                if compatible(strat_name, program):  # instrument match
                    result = run(trades, program)
                    edge = result.ev_per_ticket / baseline.ev_per_ticket
                    best_edge = max(best_edge, edge)
            
            rankings.append({
                'firm': firm_name,
                'program': program.name,
                'fee': program.fee,
                'coinflip_ev': baseline.ev_per_ticket,
                'best_edge_ratio': best_edge,
                'recommended': best_edge > 1.0
            })
    
    df = pd.DataFrame(rankings)
    df = df.sort_values('best_edge_ratio', ascending=False)
    return df
```

Output saved to `data/firm_rankings.csv` and Quant Dash UI.

---

## 🚀 USAGE

```bash
# Run manually
cd loops/rules_watcher
python -m watcher

# Scheduled (cron)
0 */6 * * * cd /path/to/Trishul/loops/rules_watcher && python -m watcher
```

---

## 🔗 INTEGRATION

- **Writes to**: `config/firms.yaml` (on confirmed changes)
- **Reads from**: `config/firms.yaml` (current rules)
- **Uses**: `dash/quant_dash/simulator/prop_simulator.py`
- **Outputs to**: `logs/rules_watcher/{timestamp}.json`, Quant Dash UI
- **Alerts**: Discord webhook, email, file

---

## 📝 STATUS

**NOT YET IMPLEMENTED** — Phase 0 item

Priority: After `config/firms.yaml` is complete and prop simulator is working.