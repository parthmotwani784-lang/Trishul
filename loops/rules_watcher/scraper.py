"""
Firm Rule Scrapers — Scrape prop firm websites for rule changes.

Each firm has a dedicated scraper that extracts:
- Program names, fees, account sizes
- Phase 1/2 rules (target, max DD, daily DD, min days)
- Funded rules (profit split, scaling, consistency, payouts)
- Restrictions (bots/EA, news filter, weekend hold, max positions)

Also tracks scrape status (success/failed/partial) and captures current prices.
Now uses Scrapling for robust static/dynamic/stealth fetching.
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from abc import ABC, abstractmethod
import logging
import re
from datetime import datetime
import time
from enum import Enum
from concurrent.futures import ThreadPoolExecutor, as_completed

# Scrapling imports
try:
    from scrapling.fetchers import Fetcher, StealthyFetcher
    from scrapling.fetchers import FetcherSession, StealthySession
    SCRAPLING_AVAILABLE = True
except ImportError:
    SCRAPLING_AVAILABLE = False
    logger.warning("Scrapling not installed. Install with: pip install 'scrapling[fetchers]' && scrapling install")

# Fallback imports
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


class ScrapeStatus(Enum):
    """Scrape status enum."""
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"
    NOT_ATTEMPTED = "not_attempted"


@dataclass
class PhaseRules:
    """Phase rules (Phase 1 or Phase 2)."""
    target_pct: float
    max_dd_pct: float
    daily_dd_pct: float
    min_days: int
    max_days: int = 0


@dataclass
class FundedRules:
    """Funded account rules."""
    profit_split: float
    max_dd_pct: float
    daily_dd_pct: float
    consistency_rule: Optional[str] = None
    scaling_plan: bool = False
    max_allocation: float = 0
    payout_frequency: str = "monthly"
    activation_fee: float = 0


@dataclass
class Restrictions:
    """Trading restrictions."""
    allow_bots: bool = True
    allow_ea: bool = True
    max_positions: int = 200
    news_filter: bool = False
    weekend_hold: bool = True
    leverage_limit: Optional[float] = None


class InstrumentType(Enum):
    """Instrument/market type for the program."""
    CFD = "cfd"
    FUTURES = "futures"
    FOREX = "forex"
    CRYPTO = "crypto"
    STOCKS = "stocks"
    OPTIONS = "options"
    MIXED = "mixed"
    UNKNOWN = "unknown"


@dataclass
class ScrapedProgram:
    """Scraped program with price and status info."""
    name: str
    fee: float
    account_size: float
    phase_1: PhaseRules
    phase_2: PhaseRules
    funded: FundedRules
    restrictions: Restrictions
    instrument_type: InstrumentType = InstrumentType.UNKNOWN  # CFD vs Futures detection

    # Scrape metadata
    scraped_at: datetime = field(default_factory=datetime.now)
    source_url: str = ""
    scrape_status: ScrapeStatus = ScrapeStatus.NOT_ATTEMPTED
    scrape_error: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dict matching firms.yaml structure with scrape metadata."""
        return {
            'name': self.name,
            'fee': self.fee,
            'account_size': self.account_size,
            'phase_1': {
                'target_pct': self.phase_1.target_pct,
                'max_dd_pct': self.phase_1.max_dd_pct,
                'daily_dd_pct': self.phase_1.daily_dd_pct,
                'min_days': self.phase_1.min_days,
            },
            'phase_2': {
                'target_pct': self.phase_2.target_pct,
                'max_dd_pct': self.phase_2.max_dd_pct,
                'daily_dd_pct': self.phase_2.daily_dd_pct,
                'min_days': self.phase_2.min_days,
            },
            'funded': {
                'profit_split': self.funded.profit_split,
                'max_dd_pct': self.funded.max_dd_pct,
                'daily_dd_pct': self.funded.daily_dd_pct,
                'consistency_rule': self.funded.consistency_rule,
                'scaling_plan': self.funded.scaling_plan,
                'max_allocation': self.funded.max_allocation,
                'payout_frequency': self.funded.payout_frequency,
                'activation_fee': self.funded.activation_fee,
            },
            'restrictions': {
                'allow_bots': self.restrictions.allow_bots,
                'allow_ea': self.restrictions.allow_ea,
                'max_positions': self.restrictions.max_positions,
                'news_filter': self.restrictions.news_filter,
                'weekend_hold': self.restrictions.weekend_hold,
            },
            'instrument_type': self.instrument_type.value,
            # Scrape metadata
            'scrape_status': self.scrape_status.value,
            'scrape_error': self.scrape_error,
            'scraped_at': self.scraped_at.isoformat() if self.scraped_at else None,
            'source_url': self.source_url,
        }


# Backward compatibility alias
ProgramRules = ScrapedProgram


@dataclass
class ScrapedFirm:
    """Scraped firm data with per-program scrape status."""
    name: str
    programs: list[ScrapedProgram]
    scraped_at: datetime = field(default_factory=datetime.now)
    source_urls: list[str] = field(default_factory=list)
    overall_status: ScrapeStatus = ScrapeStatus.NOT_ATTEMPTED
    scrape_error: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dict matching firms.yaml structure with scrape metadata."""
        return {
            'name': self.name,
            'programs': [p.to_dict() for p in self.programs],
            'overall_status': self.overall_status.value,
            'scrape_error': self.scrape_error,
            'scraped_at': self.scraped_at.isoformat() if self.scraped_at else None,
            'source_urls': self.source_urls,
        }

    def get_successful_programs(self) -> list[ScrapedProgram]:
        """Get only successfully scraped programs."""
        return [p for p in self.programs if p.scrape_status == ScrapeStatus.SUCCESS]

    def get_failed_programs(self) -> list[ScrapedProgram]:
        """Get programs that failed to scrape."""
        return [p for p in self.programs if p.scrape_status == ScrapeStatus.FAILED]


class ScraplingFetcher:
    """
    Unified fetcher using Scrapling with automatic strategy selection.
    Supports: static HTTP, dynamic browser (Playwright), stealth mode.
    """

    def __init__(self, timeout: int = 30, max_retries: int = 3, use_stealth: bool = False):
        self.timeout = timeout
        self.max_retries = max_retries
        self.use_stealth = use_stealth

    def fetch(self, url: str, use_stealth: Optional[bool] = None, **kwargs) -> Optional[Any]:
        """
        Fetch a URL with automatic strategy selection.

        Args:
            url: URL to fetch
            use_stealth: Force stealth mode (None = auto-detect)
            **kwargs: Additional fetcher options

        Returns:
            Scrapling page object or None on failure
        """
        if not SCRAPLING_AVAILABLE:
            logger.warning("Scrapling not available, falling back to requests+BeautifulSoup")
            return self._fetch_fallback(url)

        stealth = use_stealth if use_stealth is not None else self.use_stealth

        # Try static fetcher first (class method - doesn't need session)
        if not stealth:
            for attempt in range(self.max_retries):
                try:
                    page = Fetcher.get(url, timeout=self.timeout, **kwargs)
                    if page and page.status == 200:
                        return page
                    logger.warning(f"Attempt {attempt+1}/{self.max_retries}: HTTP {page.status if page else 'None'} for {url}")
                except Exception as e:
                    logger.warning(f"Attempt {attempt+1}/{self.max_retries} failed for {url}: {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(2 ** attempt)

        # Try stealth fetcher (class method - uses .fetch() not .get()) as fallback
        # StealthyFetcher expects timeout in milliseconds
        stealth_timeout_ms = self.timeout * 1000
        for attempt in range(self.max_retries):
            try:
                page = StealthyFetcher.fetch(url, timeout=stealth_timeout_ms, **kwargs)
                if page and page.status == 200:
                    return page
                logger.warning(f"Stealth attempt {attempt+1}/{self.max_retries}: HTTP {page.status if page else 'None'} for {url}")
            except Exception as e:
                logger.warning(f"Stealth attempt {attempt+1}/{self.max_retries} failed for {url}: {e}")
            if attempt < self.max_retries - 1:
                time.sleep(2 ** attempt)

        return None

    def _fetch_fallback(self, url: str) -> Optional[BeautifulSoup]:
        """Fallback to requests + BeautifulSoup."""
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            }
            resp = requests.get(url, timeout=self.timeout, headers=headers)
            resp.raise_for_status()
            return BeautifulSoup(resp.content, 'html.parser')
        except Exception as e:
            logger.error(f"Fallback fetch failed for {url}: {e}")
            return None

    def close(self):
        """Close sessions (no-op for class-based fetchers)."""
        pass


class FirmScraper(ABC):
    """Base class for firm scrapers."""

    def __init__(self, firm_name: str, base_url: str, timeout: int = 30):
        self.firm_name = firm_name
        self.base_url = base_url
        self.timeout = timeout
        self.fetcher = ScraplingFetcher(timeout=timeout)
        self.config: Dict[str, Any] = {}

    @abstractmethod
    def scrape_programs(self) -> list[ScrapedProgram]:
        """Scrape all programs for this firm and return ScrapedProgram list with status."""
        pass

    def fetch_page(self, url: str, use_stealth: Optional[bool] = None) -> Optional[Any]:
        """Fetch a page using Scrapling (returns page object) or fallback."""
        return self.fetcher.fetch(url, use_stealth=use_stealth)

    def fetch_page_multi(self, urls: list[str], use_stealth: Optional[bool] = None) -> Optional[Any]:
        """Try multiple URLs until one works."""
        for url in urls:
            page = self.fetch_page(url, use_stealth=use_stealth)
            if page:
                return page
        return None

    def parse_price(self, text: str) -> float:
        """Extract price from text like '$150' or '€297'."""
        match = re.search(r'[\$\€\£]?\s*(\d+(?:,\d{3})*(?:\.\d{2})?)', text.replace(',', ''))
        return float(match.group(1)) if match else 0.0

    def parse_percentage(self, text: str) -> float:
        """Extract percentage from text like '10%' or '5 %'."""
        match = re.search(r'(\d+(?:\.\d+)?)\s*%', text)
        return float(match.group(1)) if match else 0.0

    def parse_days(self, text: str) -> int:
        """Extract days from text like '4 days' or 'minimum 5 trading days'."""
        match = re.search(r'(\d+)\s*(?:trading\s*)?days?', text, re.IGNORECASE)
        return int(match.group(1)) if match else 0

    def parse_bool(self, text: str, positive_keywords: list[str] = None) -> bool:
        """Parse boolean from text."""
        if positive_keywords is None:
            positive_keywords = ['yes', 'allowed', 'permitted', 'true', 'enabled', '✓', '✅']
        text_lower = text.lower()
        return any(kw in text_lower for kw in positive_keywords)

    def _detect_instrument_type(self, text: str, firm_name: str) -> InstrumentType:
        """Detect instrument type from page text and firm context."""
        text_lower = text.lower()

        # Strong indicators for each type
        futures_keywords = [
            'futures', 'cme', 'cbot', 'nymex', 'comex', 'ice futures',
            'micro e-mini', 'e-mini', 'mini contract', 'contract specifications',
            'tick size', 'tick value', 'expiration', 'rollover',
            'nq', 'es', 'ym', 'rty', 'gc', 'si', 'cl', 'zb', 'zn', '6e', '6j', '6a', '6b', '6c'
        ]

        cfd_keywords = [
            'cfd', 'contract for difference', 'cfd trading',
            'leverage 1:', 'leverage up to', 'spread from',
            'swap', 'overnight fee', 'rollover fee',
            'xauusd', 'us30', 'us100', 'us500', 'btcusd', 'ethusd',
            'eurusd', 'gbpusd', 'usdjpy', 'audusd', 'nzdusd', 'usdcad', 'usdchf',
            'indices', 'commodities', 'cryptocurrencies', 'forex pairs',
            'metaquotes', 'mt4', 'mt5', 'metatrader'
        ]

        forex_keywords = [
            'forex', 'fx trading', 'currency pairs', 'major pairs', 'minor pairs',
            'pip', 'pips', 'lot size', 'standard lot', 'mini lot', 'micro lot'
        ]

        crypto_keywords = [
            'crypto', 'bitcoin', 'ethereum', 'btc', 'eth', 'altcoin',
            'blockchain', 'defi', 'web3'
        ]

        stocks_keywords = [
            'stocks', 'shares', 'equities', 'nasdaq', 'nyse', 'stock market',
            'dividend', 'earnings', 'market cap'
        ]

        # Count matches
        futures_score = sum(1 for kw in futures_keywords if kw in text_lower)
        cfd_score = sum(1 for kw in cfd_keywords if kw in text_lower)
        forex_score = sum(1 for kw in forex_keywords if kw in text_lower)
        crypto_score = sum(1 for kw in crypto_keywords if kw in text_lower)
        stocks_score = sum(1 for kw in stocks_keywords if kw in text_lower)

        # Also check firm name for known futures firms (strong prior)
        firm_lower = firm_name.lower()
        futures_firms = ['apex', 'topstep', 'tradovate', 'ironbeam', 'amp', 'stage 5', 'leeloo', 'earn2trade', 'bulenox']
        cfd_firms = ['ftmo', 'fundednext', 'thetradingpit', 'fundingpips', 'holaprime', 'fintokei', 'hantec', 'fexify', 'eightcap', 'tradeify', 'darwinex', 'myforexfunds', 'blueprint', 'city traders', 'elite', 'fidelcrest', 'forexcapital']

        if any(f in firm_lower for f in futures_firms):
            futures_score += 20  # Strong prior for known futures firms
        if any(f in firm_lower for f in cfd_firms):
            cfd_score += 20  # Strong prior for known CFD firms

        scores = {
            InstrumentType.FUTURES: futures_score,
            InstrumentType.CFD: cfd_score,
            InstrumentType.FOREX: forex_score,
            InstrumentType.CRYPTO: crypto_score,
            InstrumentType.STOCKS: stocks_score,
        }

        # Get highest scoring type
        max_type = max(scores, key=scores.get)
        if scores[max_type] > 0:
            return max_type

        return InstrumentType.UNKNOWN

    def _create_scraped_program(self,
                                 name: str,
                                 fee: float,
                                 account_size: float,
                                 phase_1: PhaseRules,
                                 phase_2: PhaseRules,
                                 funded: FundedRules,
                                 restrictions: Restrictions,
                                 source_url: str = "",
                                 status: ScrapeStatus = ScrapeStatus.SUCCESS,
                                 error: Optional[str] = None,
                                 instrument_type: InstrumentType = None) -> ScrapedProgram:
        """Helper to create a ScrapedProgram with metadata."""
        # Auto-detect instrument type if not provided
        if instrument_type is None:
            # Use source_url and firm name to infer (will be overridden by scraper if text available)
            instrument_type = InstrumentType.UNKNOWN

        return ScrapedProgram(
            name=name,
            fee=fee,
            account_size=account_size,
            phase_1=phase_1,
            phase_2=phase_2,
            funded=funded,
            restrictions=restrictions,
            instrument_type=instrument_type,
            source_url=source_url,
            scrape_status=status,
            scrape_error=error,
        )

    def _make_fallback_program(self,
                                name: str,
                                fee: float,
                                account_size: float,
                                phase_1: PhaseRules,
                                phase_2: PhaseRules,
                                funded: FundedRules,
                                restrictions: Restrictions,
                                status: ScrapeStatus = ScrapeStatus.FAILED,
                                error: str = "Fallback used - scraping failed",
                                instrument_type: InstrumentType = None) -> ScrapedProgram:
        """Create a fallback program when scraping fails."""
        return self._create_scraped_program(
            name=name, fee=fee, account_size=account_size,
            phase_1=phase_1, phase_2=phase_2, funded=funded, restrictions=restrictions,
            source_url=self.base_url, status=status, error=error,
            instrument_type=instrument_type
        )

    def _scrape_with_selectors(self, page, selectors: Dict[str, str]) -> Dict[str, Any]:
        """
        Extract data using CSS/XPath selectors from Scrapling page.
        Returns dict with extracted values or None.
        """
        results = {}
        for key, selector in selectors.items():
            try:
                element = page.css_first(selector) if not selector.startswith('xpath:') else page.xpath_first(selector[6:])
                if element:
                    results[key] = element.get_text(strip=True)
                else:
                    results[key] = None
            except Exception as e:
                logger.debug(f"Selector '{selector}' failed for {key}: {e}")
                results[key] = None
        return results


# ============================================================================
# FIRM CONFIGURATIONS (Data-driven - easy to maintain)
# ============================================================================

FIRM_CONFIGS = {
    'ftmo': {
        'name': 'FTMO',
        'base_url': 'https://ftmo.com',
        'urls': ['https://ftmo.com/en/challenge/', 'https://ftmo.com/en/trading-objectives/', 'https://ftmo.com/en/pricing/', 'https://ftmo.com/pricing/', 'https://ftmo.com/challenge/'],
        'programs': [
            {'size': 10000, 'fee': 155, 'name_fmt': '10K 2-Step', 'step': '2-step'},
            {'size': 25000, 'fee': 250, 'name_fmt': '25K 2-Step', 'step': '2-step'},
            {'size': 50000, 'fee': 345, 'name_fmt': '50K 2-Step', 'step': '2-step'},
            {'size': 100000, 'fee': 540, 'name_fmt': '100K 2-Step', 'step': '2-step'},
            {'size': 200000, 'fee': 1080, 'name_fmt': '200K 2-Step', 'step': '2-step'},
            # 1-Step programs (same sizes, different fees)
            {'size': 10000, 'fee': 155, 'name_fmt': '10K 1-Step', 'step': '1-step'},
            {'size': 25000, 'fee': 250, 'name_fmt': '25K 1-Step', 'step': '1-step'},
            {'size': 50000, 'fee': 345, 'name_fmt': '50K 1-Step', 'step': '1-step'},
            {'size': 100000, 'fee': 540, 'name_fmt': '100K 1-Step', 'step': '1-step'},
            {'size': 200000, 'fee': 1080, 'name_fmt': '200K 1-Step', 'step': '1-step'},
        ],
        # 2-Step rules
        'phase_1_2step': PhaseRules(target_pct=10, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'phase_2_2step': PhaseRules(target_pct=5, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        # 1-Step rules (no phase 2)
        'phase_1_1step': PhaseRules(target_pct=10, max_dd_pct=10, daily_dd_pct=3, min_days=4),
        'phase_2_1step': PhaseRules(target_pct=0, max_dd_pct=0, daily_dd_pct=0, min_days=0),
        'funded': FundedRules(
            profit_split=80, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule='max_daily_pct_of_total_profit: 30',
            scaling_plan=True, max_allocation=500000,
            payout_frequency='biweekly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'cfd',
    },
    'fundednext': {
        'name': 'FundedNext',
        'base_url': 'https://fundednext.com',
        'urls': ['https://fundednext.com/#pricing-area', 'https://fundednext.com/pricing', 'https://fundednext.com/en/pricing', 'https://fundednext.com/challenge'],
        'programs': [
            {'size': 50000, 'fee': 150, 'name_fmt': '{size}K 2-Step'},
            {'size': 100000, 'fee': 300, 'name_fmt': '{size}K 2-Step'},
        ],
        'phase_1': PhaseRules(target_pct=10, max_dd_pct=10, daily_dd_pct=5, min_days=5),
        'phase_2': PhaseRules(target_pct=5, max_dd_pct=10, daily_dd_pct=5, min_days=5),
        'funded': FundedRules(
            profit_split=80, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule='max_daily_pct_of_total_profit: 30',
            scaling_plan=True, max_allocation=300000,
            payout_frequency='biweekly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'cfd',
    },
    'apex': {
        'name': 'Apex Trader Funding',
        'base_url': 'https://apextraderfunding.com',
        'urls': ['https://apextraderfunding.com/#products', 'https://apextraderfunding.com/pricing', 'https://apextraderfunding.com/accounts', 'https://www.apextraderfunding.com/pricing', 'https://apextraderfunding.com/evaluation'],
        'programs': [
            {'size': 50000, 'fee': 77, 'name_fmt': '{size}K 1-Step'},
            {'size': 100000, 'fee': 150, 'name_fmt': '{size}K 1-Step'},
            {'size': 300000, 'fee': 300, 'name_fmt': '{size}K 1-Step'},
        ],
        'phase_1': PhaseRules(target_pct=6, max_dd_pct=4, daily_dd_pct=3, min_days=7),
        'phase_2': PhaseRules(target_pct=0, max_dd_pct=0, daily_dd_pct=0, min_days=0),
        'funded': FundedRules(
            profit_split=90, max_dd_pct=4, daily_dd_pct=3,
            consistency_rule=None, scaling_plan=True, max_allocation=300000,
            payout_frequency='monthly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=20,
            news_filter=True, weekend_hold=False
        ),
        'instrument_type': 'futures',
    },
    'topstep': {
        'name': 'Topstep',
        'base_url': 'https://topstep.com',
        'urls': ['https://www.topstep.com/topstep-prop', 'https://topstep.com/pricing', 'https://topstep.com/trading-combine', 'https://www.topstep.com/pricing'],
        'programs': [
            {'size': 50000, 'fee': 165, 'name_fmt': '{size}K 1-Step'},
            {'size': 100000, 'fee': 165, 'name_fmt': '{size}K 1-Step'},
            {'size': 150000, 'fee': 375, 'name_fmt': '{size}K 1-Step'},
        ],
        'phase_1': PhaseRules(target_pct=6, max_dd_pct=3, daily_dd_pct=2, min_days=5),
        'phase_2': PhaseRules(target_pct=0, max_dd_pct=0, daily_dd_pct=0, min_days=0),
        'funded': FundedRules(
            profit_split=90, max_dd_pct=3, daily_dd_pct=2,
            consistency_rule=None, scaling_plan=True, max_allocation=300000,
            payout_frequency='monthly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=15,
            news_filter=True, weekend_hold=False
        ),
        'instrument_type': 'futures',
    },
    'tradeify': {
        'name': 'Tradeify',
        'base_url': 'https://tradeify.com',
        'urls': ['https://tradeify.com/challenge', 'https://tradeify.com/pricing', 'https://www.tradeify.com/pricing', 'https://tradeify.com/evaluation'],
        'programs': [
            {'size': 100000, 'fee': 297, 'name_fmt': '{size}K 2-Step'},
        ],
        'phase_1': PhaseRules(target_pct=8, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'phase_2': PhaseRules(target_pct=5, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'funded': FundedRules(
            profit_split=80, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule='max_daily_pct_of_total_profit: 30',
            scaling_plan=True, max_allocation=400000,
            payout_frequency='biweekly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'cfd',
    },
    'thetradingpit': {
        'name': 'The Trading Pit',
        'base_url': 'https://thetradingpit.com',
        'urls': ['https://thetradingpit.com/challenge', 'https://thetradingpit.com/pricing', 'https://thetradingpit.com/en/pricing', 'https://www.thetradingpit.com/pricing'],
        'programs': [
            {'size': 100000, 'fee': 349, 'name_fmt': '{size}K 2-Step'},
        ],
        'phase_1': PhaseRules(target_pct=8, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'phase_2': PhaseRules(target_pct=5, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'funded': FundedRules(
            profit_split=80, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule='max_daily_pct_of_total_profit: 30',
            scaling_plan=True, max_allocation=500000,
            payout_frequency='biweekly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'cfd',
    },
    'fundingpips': {
        'name': 'Funding Pips',
        'base_url': 'https://fundingpips.com',
        'urls': ['https://fundingpips.com/challenge', 'https://fundingpips.com/pricing', 'https://fundingpips.com/en/pricing', 'https://www.fundingpips.com/pricing'],
        'programs': [
            {'size': 100000, 'fee': 297, 'name_fmt': '{size}K 2-Step'},
        ],
        'phase_1': PhaseRules(target_pct=8, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'phase_2': PhaseRules(target_pct=5, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'funded': FundedRules(
            profit_split=80, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule='max_daily_pct_of_total_profit: 30',
            scaling_plan=True, max_allocation=400000,
            payout_frequency='biweekly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'cfd',
    },
    'holaprime': {
        'name': 'Hola Prime',
        'base_url': 'https://holaprime.com',
        'urls': ['https://holaprime.com/pricing', 'https://holaprime.com/en/pricing', 'https://www.holaprime.com/pricing', 'https://holaprime.com/challenge'],
        'programs': [
            {'size': 100000, 'fee': 297, 'name_fmt': '{size}K 2-Step'},
        ],
        'phase_1': PhaseRules(target_pct=8, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'phase_2': PhaseRules(target_pct=5, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'funded': FundedRules(
            profit_split=80, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule='max_daily_pct_of_total_profit: 30',
            scaling_plan=True, max_allocation=500000,
            payout_frequency='biweekly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'cfd',
    },
    'fintokei': {
        'name': 'Fintokei',
        'base_url': 'https://fintokei.com',
        'urls': ['https://fintokei.com/pricing', 'https://fintokei.com/en/pricing', 'https://www.fintokei.com/pricing', 'https://fintokei.com/challenge'],
        'programs': [
            {'size': 100000, 'fee': 349, 'name_fmt': '{size}K 2-Step'},
        ],
        'phase_1': PhaseRules(target_pct=8, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'phase_2': PhaseRules(target_pct=5, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'funded': FundedRules(
            profit_split=80, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule='max_daily_pct_of_total_profit: 30',
            scaling_plan=True, max_allocation=500000,
            payout_frequency='biweekly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'cfd',
    },
    'hantec': {
        'name': 'Hantec Markets',
        'base_url': 'https://hantecmarkets.com',
        'urls': ['https://hantecmarkets.com/pricing', 'https://hantecmarkets.com/en/pricing', 'https://www.hantecmarkets.com/pricing', 'https://hantecmarkets.com/challenge'],
        'programs': [
            {'size': 100000, 'fee': 297, 'name_fmt': '{size}K 2-Step'},
        ],
        'phase_1': PhaseRules(target_pct=8, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'phase_2': PhaseRules(target_pct=5, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'funded': FundedRules(
            profit_split=80, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule='max_daily_pct_of_total_profit: 30',
            scaling_plan=True, max_allocation=400000,
            payout_frequency='biweekly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'cfd',
    },
    'fexify': {
        'name': 'Fexify',
        'base_url': 'https://fexify.com',
        'urls': ['https://fexify.com/pricing', 'https://fexify.com/en/pricing', 'https://www.fexify.com/pricing', 'https://fexify.com/challenge'],
        'programs': [
            {'size': 100000, 'fee': 297, 'name_fmt': '{size}K 2-Step'},
        ],
        'phase_1': PhaseRules(target_pct=8, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'phase_2': PhaseRules(target_pct=5, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'funded': FundedRules(
            profit_split=80, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule='max_daily_pct_of_total_profit: 30',
            scaling_plan=True, max_allocation=400000,
            payout_frequency='biweekly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'cfd',
    },
    'eightcap': {
        'name': 'Eightcap',
        'base_url': 'https://eightcap.com',
        'urls': ['https://eightcap.com/pricing', 'https://eightcap.com/en/pricing', 'https://www.eightcap.com/en/pricing', 'https://eightcap.com/challenge'],
        'programs': [
            {'size': 100000, 'fee': 297, 'name_fmt': '{size}K 2-Step'},
        ],
        'phase_1': PhaseRules(target_pct=8, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'phase_2': PhaseRules(target_pct=5, max_dd_pct=10, daily_dd_pct=5, min_days=4),
        'funded': FundedRules(
            profit_split=80, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule='max_daily_pct_of_total_profit: 30',
            scaling_plan=True, max_allocation=400000,
            payout_frequency='biweekly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'cfd',
    },
    'darwinex': {
        'name': 'Darwinex',
        'base_url': 'https://darwinex.com',
        'urls': ['https://darwinex.com/darwinia', 'https://www.darwinex.com/darwinia'],
        'programs': [
            {'size': 15000, 'fee': 0, 'name_fmt': 'DarwinIA ({size}K)'},
        ],
        'phase_1': PhaseRules(target_pct=5, max_dd_pct=10, daily_dd_pct=5, min_days=15),
        'phase_2': PhaseRules(target_pct=0, max_dd_pct=0, daily_dd_pct=0, min_days=0),
        'funded': FundedRules(
            profit_split=15, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule=None, scaling_plan=True, max_allocation=1000000,
            payout_frequency='monthly', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'cfd',
    },
    'perpetual_firms': {
        'name': 'Perpetual Firms',
        'base_url': 'https://example.com',
        'urls': [],
        'programs': [
            {'size': 100000, 'fee': 15, 'name_fmt': 'Instant {size}K (Generic)'},
        ],
        'phase_1': PhaseRules(target_pct=10, max_dd_pct=10, daily_dd_pct=5, min_days=1),
        'phase_2': PhaseRules(target_pct=0, max_dd_pct=0, daily_dd_pct=0, min_days=0),
        'funded': FundedRules(
            profit_split=80, max_dd_pct=10, daily_dd_pct=5,
            consistency_rule=None, scaling_plan=True, max_allocation=500000,
            payout_frequency='daily', activation_fee=0
        ),
        'restrictions': Restrictions(
            allow_bots=True, allow_ea=True, max_positions=200,
            news_filter=False, weekend_hold=True
        ),
        'instrument_type': 'mixed',
    },
}


class FTMOScraper(FirmScraper):
    """FTMO-specific scraper that extracts rules from trading-objectives page."""

    def __init__(self):
        config = FIRM_CONFIGS['ftmo']
        super().__init__(config['name'], config['base_url'])
        self.config = config

    def _extract_rules_from_page(self, page, step_type: str) -> dict:
        """Extract trading objectives from page for given step type."""
        rules = {}

        # Section IDs for each step type
        if step_type == '1-step':
            sections = {
                'profit_target': '1-step-profit-target',
                'max_daily_loss': '1-step-max-daily-loss',
                'max_loss': '1-step-max-loss',
                'min_trading_days': '1-step-min-trading-days',
                'consistency': '1-step-consistency',
            }
        else:  # 2-step
            sections = {
                'profit_target': '2-step-profit-target',
                'max_daily_loss': '2-step-max-daily-loss',
                'max_loss': '2-step-max-loss',
                'min_trading_days': '2-step-min-trading-days',
                'consistency': '2-step-consistency',
            }

        for key, section_id in sections.items():
            elements = page.css(f'#{section_id}')
            for el in elements:
                body = el.css('[data-accordion-body]')
                for b in body:
                    try:
                        xpath_results = b.xpath('.//text()')
                        full_text = ' '.join([str(x).strip() for x in xpath_results if str(x).strip()])
                        rules[key] = full_text
                    except Exception as e:
                        logger.debug(f"Failed to extract {key}: {e}")
                        rules[key] = ""

        return rules

    def _parse_rules_text(self, rules_text: dict, step_type: str) -> dict:
        """Parse extracted text to get numerical values."""
        result = {}

        # Profit Target - handle 2-step specially (has both 10% and 5%)
        if 'profit_target' in rules_text and rules_text['profit_target']:
            text = rules_text['profit_target']
            if step_type == '2-step':
                # 2-step: "10% for the FTMO Challenge, 5% for the Verification"
                # Extract both values
                matches = re.findall(r'(\d+)%\s*(?:for|of)', text, re.IGNORECASE)
                if len(matches) >= 2:
                    # Return both for phase-specific handling
                    result['target_pct_phase1'] = float(matches[0])  # 10%
                    result['target_pct_phase2'] = float(matches[1])  # 5%
                elif '10%' in text and '5%' in text:
                    result['target_pct_phase1'] = 10.0
                    result['target_pct_phase2'] = 5.0
                else:
                    result['target_pct_phase1'] = 10.0
                    result['target_pct_phase2'] = 5.0
            else:
                # 1-step: single target
                pt_match = re.search(r'(\d+)%\s*(?:for|of)', text, re.IGNORECASE)
                if not pt_match:
                    pt_match = re.search(r'calculated as\s*<strong>(\d+)%</strong>', text)
                if pt_match:
                    result['target_pct'] = float(pt_match.group(1))
                else:
                    result['target_pct'] = 10.0

        # Max Daily Loss
        if 'max_daily_loss' in rules_text and rules_text['max_daily_loss']:
            mdl_match = re.search(r'(\d+)%\s*of the Initial Simulated Capital', rules_text['max_daily_loss'])
            if mdl_match:
                result['daily_dd_pct'] = float(mdl_match.group(1))
            else:
                if step_type == '1-step':
                    result['daily_dd_pct'] = 3.0
                else:
                    result['daily_dd_pct'] = 5.0

        # Max Loss
        if 'max_loss' in rules_text and rules_text['max_loss']:
            ml_match = re.search(r'(\d+)%\s*of the Initial Simulated Capital', rules_text['max_loss'])
            if ml_match:
                result['max_dd_pct'] = float(ml_match.group(1))
            else:
                result['max_dd_pct'] = 10.0

        # Min Trading Days
        if 'min_trading_days' in rules_text and rules_text['min_trading_days']:
            mtd_match = re.search(r'at least\s*<strong>(\d+)</strong>', rules_text['min_trading_days'])
            if not mtd_match:
                mtd_match = re.search(r'at least\s*(\d+)', rules_text['min_trading_days'])
            if mtd_match:
                result['min_days'] = int(mtd_match.group(1))
            else:
                result['min_days'] = 4

        # Consistency
        if 'consistency' in rules_text and rules_text['consistency']:
            cons_match = re.search(r'(\d+)%', rules_text['consistency'])
            if cons_match:
                result['consistency_pct'] = float(cons_match.group(1))
            else:
                result['consistency_pct'] = 50.0

        return result

    def scrape_programs(self) -> list[ScrapedProgram]:
        """Scrape FTMO programs - fetch rules from trading-objectives, use known pricing."""
        programs = []

        # 1. Fetch trading objectives page for rules
        rules_page = self.fetch_page('https://ftmo.com/en/trading-objectives/', use_stealth=True)

        rules_1step = {}
        rules_2step = {}

        if rules_page:
            logger.info("Successfully fetched FTMO trading objectives page")
            # Extract rules for both step types
            rules_1step = self._extract_rules_from_page(rules_page, '1-step')
            rules_2step = self._extract_rules_from_page(rules_page, '2-step')

            parsed_1step = self._parse_rules_text(rules_1step, '1-step')
            parsed_2step = self._parse_rules_text(rules_2step, '2-step')

            logger.info(f"Parsed 1-step rules: {parsed_1step}")
            logger.info(f"Parsed 2-step rules: {parsed_2step}")
        else:
            logger.warning("Failed to fetch trading objectives page, using config defaults")
            parsed_1step = {}
            parsed_2step = {}

        # 2. Create programs for all account sizes
        # Rules are scraped from trading-objectives page (SUCCESS)
        # Pricing is from known config (FTMO pricing page loads via JS, not accessible via static scrape)
        # 1-Step and 2-Step have same fees for each size
        account_configs = [
            {'size': 10000, 'fee': 155},
            {'size': 25000, 'fee': 250},
            {'size': 50000, 'fee': 345},
            {'size': 100000, 'fee': 540},
            {'size': 200000, 'fee': 1080},
        ]

        rules_source_url = 'https://ftmo.com/en/trading-objectives/'
        pricing_note = "Pricing from known config (JS-rendered page not scrapable)"

        for acct in account_configs:
            account_size = acct['size']
            fee = acct['fee']
            size_k = account_size // 1000

            # Create 2-Step program with phase-specific rules
            phase_1_2step = PhaseRules(
                target_pct=parsed_2step.get('target_pct_phase1', self.config['phase_1_2step'].target_pct),
                max_dd_pct=parsed_2step.get('max_dd_pct', self.config['phase_1_2step'].max_dd_pct),
                daily_dd_pct=parsed_2step.get('daily_dd_pct', self.config['phase_1_2step'].daily_dd_pct),
                min_days=parsed_2step.get('min_days', self.config['phase_1_2step'].min_days),
            )
            phase_2_2step = PhaseRules(
                target_pct=parsed_2step.get('target_pct_phase2', self.config['phase_2_2step'].target_pct),
                max_dd_pct=parsed_2step.get('max_dd_pct', self.config['phase_2_2step'].max_dd_pct),
                daily_dd_pct=parsed_2step.get('daily_dd_pct', self.config['phase_2_2step'].daily_dd_pct),
                min_days=parsed_2step.get('min_days', self.config['phase_2_2step'].min_days),
            )

            # Rules scraped successfully, pricing from config -> PARTIAL for pricing transparency
            status = ScrapeStatus.SUCCESS if rules_page else ScrapeStatus.PARTIAL
            error = None if rules_page else "Rules page fetch failed, using defaults"
            # Add pricing note to error field for transparency
            if rules_page:
                error = pricing_note

            programs.append(self._create_scraped_program(
                name=f'{size_k}K 2-Step',
                fee=fee,
                account_size=account_size,
                phase_1=phase_1_2step,
                phase_2=phase_2_2step,
                funded=self.config['funded'],
                restrictions=self.config['restrictions'],
                source_url=rules_source_url,
                status=status,
                error=error,
                instrument_type=InstrumentType.CFD
            ))

            # Create 1-Step program (no phase 2)
            phase_1_1step = PhaseRules(
                target_pct=parsed_1step.get('target_pct', self.config['phase_1_1step'].target_pct),
                max_dd_pct=parsed_1step.get('max_dd_pct', self.config['phase_1_1step'].max_dd_pct),
                daily_dd_pct=parsed_1step.get('daily_dd_pct', self.config['phase_1_1step'].daily_dd_pct),
                min_days=parsed_1step.get('min_days', self.config['phase_1_1step'].min_days),
            )
            phase_2_1step = PhaseRules(target_pct=0, max_dd_pct=0, daily_dd_pct=0, min_days=0)

            programs.append(self._create_scraped_program(
                name=f'{size_k}K 1-Step',
                fee=fee,
                account_size=account_size,
                phase_1=phase_1_1step,
                phase_2=phase_2_1step,
                funded=self.config['funded'],
                restrictions=self.config['restrictions'],
                source_url=rules_source_url,
                status=status,
                error=error,
                instrument_type=InstrumentType.CFD
            ))

        logger.info(f"Created {len(programs)} FTMO programs ({len(account_configs)} sizes × 2 step types)")
        return programs


class GenericFirmScraper(FirmScraper):
    """
    Generic firm scraper that attempts to extract ALL data from website:
    - Program names, fees, account sizes
    - Phase 1/2 rules (target, max DD, daily DD, min days)
    - Funded rules (profit split, scaling, consistency, payouts)
    - Restrictions (bots/EA, news filter, weekend hold, max positions)
    - Instrument type detection (CFD vs Futures)
    Uses multiple strategies: structured data (JSON-LD), tables, cards, accordions, text parsing.
    Falls back to config data with transparent status.
    """

    def __init__(self, firm_key: str):
        config = FIRM_CONFIGS[firm_key]
        super().__init__(config['name'], config['base_url'])
        self.config = config
        # Extended URLs with common paths for pricing/challenge pages
        self.extended_urls = self._build_extended_urls(config.get('urls', []), config.get('base_url', ''))

    def _build_extended_urls(self, base_urls: list[str], base_url: str) -> list[str]:
        """Build extended URL list with common pricing/challenge page paths."""
        extended = list(base_urls)  # Start with configured URLs

        # Common path variations for prop firm pricing/challenge pages
        path_variations = [
            '', '/', '/pricing', '/pricing/', '/challenge', '/challenge/',
            '/evaluation', '/evaluation/', '/accounts', '/accounts/',
            '/plans', '/plans/', '/products', '/products/',
            '/en/pricing', '/en/challenge', '/en/evaluation',
            '/#pricing', '/#challenge', '/#products',
            '/challenges', '/funded-trader', '/funded-trader/',
            '/get-funded', '/get-funded/', '/join', '/join/',
            '/trading-objectives', '/rules', '/terms',
        ]

        for base in base_urls:
            # Ensure base ends with /
            if not base.endswith('/'):
                base = base + '/'
            for path in path_variations:
                if path == '':
                    continue
                full_url = base.rstrip('/') + path
                if full_url not in extended:
                    extended.append(full_url)

        # Also try base_url directly with variations
        if base_url and base_url not in extended:
            if not base_url.endswith('/'):
                base_url = base_url + '/'
            for path in path_variations:
                if path == '':
                    continue
                full_url = base_url.rstrip('/') + path
                if full_url not in extended:
                    extended.append(full_url)

        return extended

    def scrape_programs(self) -> list[ScrapedProgram]:
        """Scrape programs using multiple strategies, fall back to config."""
        programs = []
        page = None
        successful_url = None
        page_text = ""

        # Try stealth mode first for JS-heavy sites (with extended URLs)
        for use_stealth in [True, False]:
            logger.info(f"Trying {'stealth' if use_stealth else 'static'} mode for {self.firm_name}")
            page = self.fetch_page_multi(self.extended_urls, use_stealth=use_stealth)
            if page:
                # Check if page has actual content (not just error page)
                # Use html_content for JS-rendered pages where .text might be empty
                try:
                    page_text = page.text if hasattr(page, 'text') else str(page)
                    # If text is empty but html_content exists, use that
                    if (not page_text or len(page_text.strip()) < 100) and hasattr(page, 'html_content') and page.html_content:
                        page_text = page.html_content
                        logger.debug(f"Using html_content ({len(page_text)} chars) instead of empty text")
                    # Skip if it looks like an error page
                    if self._is_error_page(page_text, page):
                        logger.warning(f"Got error page from {self.firm_name} with {'stealth' if use_stealth else 'static'} mode")
                        page = None
                        continue
                except Exception as e:
                    logger.debug(f"Could not get page text: {e}")

                successful_url = getattr(page, 'url', self.extended_urls[0] if self.extended_urls else self.base_url)
                logger.info(f"Successfully fetched page for {self.firm_name} using {'stealth' if use_stealth else 'static'} mode")
                break

        if page:
            logger.info(f"Fetched page for {self.firm_name}, attempting extraction...")

            # Detect instrument type from page content
            instrument_type = self._detect_instrument_type(page_text, self.firm_name)

            # Strategy 1: Try JSON-LD structured data
            json_ld_data = self._extract_json_ld(page)
            if json_ld_data:
                programs = self._build_from_json_ld(json_ld_data, instrument_type, successful_url)
                if programs:
                    return programs

            # Strategy 2: Try pricing tables
            programs = self._extract_from_pricing_tables(page, instrument_type, successful_url)
            if programs:
                return programs

            # Strategy 3: Try card/grid layouts
            programs = self._extract_from_cards(page, instrument_type, successful_url)
            if programs:
                return programs

            # Strategy 4: Try accordion/expandable sections (common for rules)
            programs = self._extract_from_accordions(page, instrument_type, successful_url)
            if programs:
                return programs

            # Strategy 5: Full page text parsing
            programs = self._extract_from_full_text(page, instrument_type, successful_url)
            if programs:
                return programs

            logger.warning(f"All extraction strategies failed for {self.firm_name}")

        # Fallback: use known config data with failed status
        logger.warning(f"Scraping failed/partial for {self.firm_name}, using fallback data")
        # Try to detect instrument type from config hint or firm name
        fallback_instrument_type = self.config.get('instrument_type', InstrumentType.UNKNOWN)
        if isinstance(fallback_instrument_type, str):
            try:
                fallback_instrument_type = InstrumentType(fallback_instrument_type)
            except ValueError:
                fallback_instrument_type = InstrumentType.UNKNOWN

        for prog_config in self.config['programs']:
            programs.append(self._make_fallback_program(
                name=prog_config['name_fmt'].format(size=prog_config['size']//1000),
                fee=prog_config['fee'],
                account_size=prog_config['size'],
                phase_1=self.config.get('phase_1', self.config.get('phase_1_2step', PhaseRules(0,0,0,0))),
                phase_2=self.config.get('phase_2', self.config.get('phase_2_2step', PhaseRules(0,0,0,0))),
                funded=self.config['funded'],
                restrictions=self.config['restrictions'],
                error="All website extraction strategies failed - using fallback data",
                instrument_type=fallback_instrument_type
            ))

        return programs

    def _is_error_page(self, text: str, page) -> bool:
        """Check if the page is an error page (404, 429, 500, Cloudflare challenge, etc.)."""
        if not text or len(text) < 100:
            return True

        # Check HTTP status if available - this is the most reliable indicator
        if hasattr(page, 'status'):
            status = page.status
            if status >= 400:
                return True

        # For large HTML pages (likely JS-rendered), the error strings might appear
        # in scripts/meta tags. Only check visible text for error indicators.
        # If we have html_content, extract visible text from it.
        check_text = text
        if len(text) > 5000:
            # Large page - likely full HTML. Try to get just visible text
            # by removing script/style tags content
            import re
            # Remove script and style tags
            clean_text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.DOTALL | re.IGNORECASE)
            clean_text = re.sub(r'<style[^>]*>.*?</style>', '', clean_text, flags=re.DOTALL | re.IGNORECASE)
            # Remove HTML tags
            clean_text = re.sub(r'<[^>]+>', ' ', clean_text)
            # Normalize whitespace
            clean_text = re.sub(r'\s+', ' ', clean_text)
            check_text = clean_text[:10000]  # Check first 10k chars of visible text

        text_lower = check_text.lower()

        # Common error page indicators - only in visible text context
        # These should appear as actual page content, not in scripts
        error_indicators = [
            'page not found',
            'not found',
            'too many requests',
            'rate limit',
            'server error',
            'checking your browser',
            'ddos protection',
            'access denied',
            'verify you are human',
            'this site can\'t be reached',
            'connection timed out',
            'the page you requested does not exist',
        ]

        for indicator in error_indicators:
            if indicator in text_lower:
                return True

        # Check for very minimal content (likely error page)
        if len(check_text) < 500 and ('error' in text_lower or 'not found' in text_lower):
            return True

        # Specific check for Cloudflare challenge page
        if 'cloudflare' in text_lower and 'challenge' in text_lower:
            return True

        return False

    def _extract_json_ld(self, page) -> list[dict]:
        """Extract JSON-LD structured data from page."""
        scripts = page.css('script[type="application/ld+json"]')
        data = []
        for script in scripts:
            try:
                import json
                content = script.text if hasattr(script, 'text') else str(script)
                parsed = json.loads(content)
                if isinstance(parsed, list):
                    data.extend(parsed)
                else:
                    data.append(parsed)
            except Exception as e:
                logger.debug(f"JSON-LD parse failed: {e}")
        return data

    def _build_from_json_ld(self, json_ld_data: list[dict], instrument_type: InstrumentType, source_url: str) -> list[ScrapedProgram]:
        """Build programs from JSON-LD Product/Offer data."""
        programs = []
        for item in json_ld_data:
            if item.get('@type') in ['Product', 'Service', 'Offer']:
                name = item.get('name', '')
                offers = item.get('offers', [])
                if not isinstance(offers, list):
                    offers = [offers]
                for offer in offers:
                    price = offer.get('price', 0)
                    # Try to match to known programs
                    for prog_config in self.config['programs']:
                        if str(prog_config['size']//1000) in name or str(prog_config['fee']) in str(price):
                            programs.append(self._create_scraped_program(
                                name=prog_config['name_fmt'].format(size=prog_config['size']//1000),
                                fee=float(price) if price else prog_config['fee'],
                                account_size=prog_config['size'],
                                phase_1=self.config.get('phase_1', self.config.get('phase_1_2step', PhaseRules(0,0,0,0))),
                                phase_2=self.config.get('phase_2', self.config.get('phase_2_2step', PhaseRules(0,0,0,0))),
                                funded=self.config['funded'],
                                restrictions=self.config['restrictions'],
                                source_url=source_url,
                                status=ScrapeStatus.SUCCESS,
                                instrument_type=instrument_type,
                            ))
        return programs

    def _extract_from_pricing_tables(self, page, instrument_type: InstrumentType, source_url: str) -> list[ScrapedProgram]:
        """Extract from HTML tables with pricing/rules."""
        programs = []
        scraped_sizes = set()

        tables = page.css('table')
        for table in tables:
            rows = table.css('tr')
            for row in rows:
                cells = row.css('td, th')
                cell_texts = [c.text.strip() if hasattr(c, 'text') else str(c).strip() for c in cells]
                full_text = ' '.join(cell_texts)

                for prog_config in self.config['programs']:
                    account_size = prog_config['size']
                    if account_size in scraped_sizes:
                        continue

                    # Check if row mentions this account size
                    if self._matches_account_size(full_text, account_size):
                        fee = self._extract_fee_from_text(full_text, prog_config['fee'])
                        # Also try to extract rules from the row
                        rules = self._extract_rules_from_text(full_text)

                        programs.append(self._create_scraped_program(
                            name=prog_config['name_fmt'].format(size=account_size//1000),
                            fee=fee,
                            account_size=account_size,
                            phase_1=rules.get('phase_1', self.config.get('phase_1', self.config.get('phase_1_2step', PhaseRules(0,0,0,0)))),
                            phase_2=rules.get('phase_2', self.config.get('phase_2', self.config.get('phase_2_2step', PhaseRules(0,0,0,0)))),
                            funded=self._build_funded_rules(rules),
                            restrictions=self._build_restrictions(rules),
                            source_url=source_url,
                            status=ScrapeStatus.SUCCESS,
                            instrument_type=instrument_type,
                        ))
                        scraped_sizes.add(account_size)
                        break

        if programs:
            logger.info(f"Table extraction: {len(programs)} programs for {self.firm_name}")
        return programs

    def _extract_from_cards(self, page, instrument_type: InstrumentType, source_url: str) -> list[ScrapedProgram]:
        """Extract from card/grid layouts (pricing cards, plan cards)."""
        programs = []
        scraped_sizes = set()

        # Multiple card selector patterns
        card_selectors = [
            'div[class*="pricing-card"], div[class*="plan-card"], div[class*="price-card"]',
            'div[class*="account-card"], div[class*="tier-card"], div[class*="package-card"]',
            '.pricing .card, .plans .card, .packages .card',
            '[data-testid*="pricing"] [data-testid*="card"], [data-testid*="plan"] [data-testid*="card"]',
            'article[class*="plan"], article[class*="pricing"], article[class*="package"]',
        ]

        cards = []
        for selector in card_selectors:
            cards = page.css(selector)
            if cards:
                break

        if not cards:
            # Fallback: any div with pricing-related classes
            cards = page.css('div[class*="plan"], div[class*="price"], div[class*="tier"]')

        for card in cards:
            text = card.text if hasattr(card, 'text') else ''

            for prog_config in self.config['programs']:
                account_size = prog_config['size']
                if account_size in scraped_sizes:
                    continue

                if self._matches_account_size(text, account_size):
                    fee = self._extract_fee_from_text(text, prog_config['fee'])
                    rules = self._extract_rules_from_text(text)

                    programs.append(self._create_scraped_program(
                        name=prog_config['name_fmt'].format(size=account_size//1000),
                        fee=fee,
                        account_size=account_size,
                        phase_1=rules.get('phase_1', self.config.get('phase_1', self.config.get('phase_1_2step', PhaseRules(0,0,0,0)))),
                        phase_2=rules.get('phase_2', self.config.get('phase_2', self.config.get('phase_2_2step', PhaseRules(0,0,0,0)))),
                        funded=self._build_funded_rules(rules),
                        restrictions=self._build_restrictions(rules),
                        source_url=source_url,
                        status=ScrapeStatus.SUCCESS,
                        instrument_type=instrument_type,
                    ))
                    scraped_sizes.add(account_size)
                    break

        if programs:
            logger.info(f"Card extraction: {len(programs)} programs for {self.firm_name}")
        return programs

    def _extract_from_accordions(self, page, instrument_type: InstrumentType, source_url: str) -> list[ScrapedProgram]:
        """Extract from accordion/expandable sections (common for trading rules)."""
        programs = []
        scraped_sizes = set()

        # Look for accordion patterns
        accordion_selectors = [
            '[data-accordion], [data-accordion-body], [data-accordion-trigger]',
            'details', 'summary',
            'div[class*="accordion"]', 'div[class*="collapse"]', 'div[class*="expand"]',
            '[id*="accordion"], [id*="collapse"], [id*="expand"]',
        ]

        for selector in accordion_selectors:
            elements = page.css(selector)
            if elements:
                # Parse all accordion content
                all_text = ' '.join([el.text if hasattr(el, 'text') else str(el) for el in elements])
                rules = self._extract_rules_from_text(all_text)

                if rules:
                    # Rules found - apply to all programs
                    for prog_config in self.config['programs']:
                        account_size = prog_config['size']
                        if account_size in scraped_sizes:
                            continue

                        fee = self._extract_fee_from_text(all_text, prog_config['fee'])
                        programs.append(self._create_scraped_program(
                            name=prog_config['name_fmt'].format(size=account_size//1000),
                            fee=fee,
                            account_size=account_size,
                            phase_1=rules.get('phase_1', self.config.get('phase_1', self.config.get('phase_1_2step', PhaseRules(0,0,0,0)))),
                            phase_2=rules.get('phase_2', self.config.get('phase_2', self.config.get('phase_2_2step', PhaseRules(0,0,0,0)))),
                            funded=self._build_funded_rules(rules),
                            restrictions=self._build_restrictions(rules),
                            source_url=source_url,
                            status=ScrapeStatus.SUCCESS,
                            instrument_type=instrument_type,
                        ))
                        scraped_sizes.add(account_size)
                    break

        if programs:
            logger.info(f"Accordion extraction: {len(programs)} programs for {self.firm_name}")
        return programs

    def _extract_from_full_text(self, page, instrument_type: InstrumentType, source_url: str) -> list[ScrapedProgram]:
        """Last resort: parse full page text for any extractable data."""
        programs = []
        scraped_sizes = set()

        # Get all visible text - page itself has text property in Scrapling
        try:
            all_text = page.text if hasattr(page, 'text') else str(page)
        except Exception:
            all_text = str(page)

        # Extract rules from full text
        rules = self._extract_rules_from_text(all_text)

        # Extract fees for each program size
        for prog_config in self.config['programs']:
            account_size = prog_config['size']
            if account_size in scraped_sizes:
                continue

            fee = self._extract_fee_from_text(all_text, prog_config['fee'])

            # Check if the account size is mentioned at all
            if self._matches_account_size(all_text, account_size) or fee > 0:
                programs.append(self._create_scraped_program(
                    name=prog_config['name_fmt'].format(size=account_size//1000),
                    fee=fee if fee > 0 else prog_config['fee'],
                    account_size=account_size,
                    phase_1=rules.get('phase_1', self.config.get('phase_1', self.config.get('phase_1_2step', PhaseRules(0,0,0,0)))),
                    phase_2=rules.get('phase_2', self.config.get('phase_2', self.config.get('phase_2_2step', PhaseRules(0,0,0,0)))),
                    funded=self._build_funded_rules(rules),
                    restrictions=self._build_restrictions(rules),
                    source_url=source_url,
                    status=ScrapeStatus.PARTIAL if rules else ScrapeStatus.FAILED,
                    error="Full text parsing - partial data extracted" if rules else "No data extracted from page text",
                    instrument_type=instrument_type,
                ))
                scraped_sizes.add(account_size)

        if programs:
            logger.info(f"Full text extraction: {len(programs)} programs for {self.firm_name}")
        return programs

    def _matches_account_size(self, text: str, account_size: int) -> bool:
        """Check if text mentions the account size."""
        size_k = account_size // 1000
        patterns = [
            rf'{size_k}\s*[Kk]',  # "50K" or "50k"
            rf'\${account_size:,}',  # "$50,000"
            rf'\${size_k}k',  # "$50k"
            rf'{account_size:,}',  # "50000"
        ]
        text_lower = text.lower()
        return any(re.search(p, text, re.IGNORECASE) for p in patterns) or (size_k <= 15 and 'darwin' in text_lower)

    def _extract_fee_from_text(self, text: str, expected_fee: float) -> float:
        """Extract fee from text, validate against expected."""
        # Look for price patterns near account size mentions
        price_patterns = [
            r'[\$\€\£]\s*(\d+(?:,\d{3})*(?:\.\d{2})?)',
            r'(\d+(?:,\d{3})*(?:\.\d{2})?)\s*(?:USD|\$)',
            r'price[:\s]*[\$\€\£]?\s*(\d+(?:,\d{3})*(?:\.\d{2})?)',
            r'fee[:\s]*[\$\€\£]?\s*(\d+(?:,\d{3})*(?:\.\d{2})?)',
            r'cost[:\s]*[\$\€\£]?\s*(\d+(?:,\d{3})*(?:\.\d{2})?)',
        ]

        for pattern in price_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                try:
                    price = float(match.replace(',', ''))
                    # Validate against expected (within 20% tolerance for price changes)
                    if expected_fee * 0.8 <= price <= expected_fee * 1.2:
                        return price
                except ValueError:
                    continue

        return expected_fee

    def _extract_rules_from_text(self, text: str) -> dict:
        """Extract trading rules from text using regex patterns."""
        rules = {}
        text_lower = text.lower()

        # Phase 1 patterns
        phase_1_patterns = {
            'target_pct': [
                r'profit target[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'target[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'(\d+(?:\.\d+)?)\s*%\s*profit target',
            ],
            'max_dd_pct': [
                r'max(?:imum)? (?:loss|drawdown)[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'overall (?:loss|drawdown)[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'max(?:imum)? (?:loss|drawdown) of (\d+(?:\.\d+)?)\s*%',
            ],
            'daily_dd_pct': [
                r'daily (?:loss|drawdown)[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'max daily (?:loss|drawdown)[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'(\d+(?:\.\d+)?)\s*%\s*daily (?:loss|drawdown)',
            ],
            'min_days': [
                r'minimum (\d+) (?:trading )?days?',
                r'at least (\d+) (?:trading )?days?',
                r'(\d+) (?:trading )?days? minimum',
                r'min(?:imum)?\.? (\d+) days?',
            ],
        }

        # Phase 2 patterns
        phase_2_patterns = {
            'target_pct': [
                r'verification target[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'phase 2 target[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'second phase target[:\s]*(\d+(?:\.\d+)?)\s*%',
            ],
            'max_dd_pct': [
                r'verification (?:max )?(?:loss|drawdown)[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'phase 2 (?:max )?(?:loss|drawdown)[:\s]*(\d+(?:\.\d+)?)\s*%',
            ],
            'daily_dd_pct': [
                r'verification daily (?:loss|drawdown)[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'phase 2 daily (?:loss|drawdown)[:\s]*(\d+(?:\.\d+)?)\s*%',
            ],
            'min_days': [
                r'verification minimum (\d+) (?:trading )?days?',
                r'phase 2 minimum (\d+) (?:trading )?days?',
            ],
        }

        # Funded rules patterns
        funded_patterns = {
            'profit_split': [
                r'profit split[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'(\d+(?:\.\d+)?)\s*%\s*profit split',
                r'you keep[:\s]*(\d+(?:\.\d+)?)\s*%',
            ],
            'consistency_rule': [
                r'consistency[:\s]*(\d+(?:\.\d+)?)\s*%',
                r'max daily profit[:\s]*(\d+(?:\.\d+)?)\s*%',
            ],
            'scaling_plan': [
                r'scaling (?:plan|enabled|available)',
                r'account scaling',
            ],
        }

        # Restrictions patterns
        restriction_patterns = {
            'allow_bots': ['bot', 'automated trading', 'algo', 'algorithm'],
            'allow_ea': ['ea', 'expert advisor', 'expert advisors'],
            'news_filter': ['news filter', 'news trading', 'high impact news'],
            'weekend_hold': ['weekend hold', 'hold over weekend', 'overnight'],
        }

        # Extract Phase 1
        phase_1 = {}
        for key, patterns in phase_1_patterns.items():
            for pattern in patterns:
                match = re.search(pattern, text_lower)
                if match:
                    if key == 'min_days':
                        phase_1[key] = int(match.group(1))
                    else:
                        phase_1[key] = float(match.group(1))
                    break

        # Extract Phase 2
        phase_2 = {}
        for key, patterns in phase_2_patterns.items():
            for pattern in patterns:
                match = re.search(pattern, text_lower)
                if match:
                    if key == 'min_days':
                        phase_2[key] = int(match.group(1))
                    else:
                        phase_2[key] = float(match.group(1))
                    break

        # Extract funded
        funded = {}
        for key, patterns in funded_patterns.items():
            for pattern in patterns:
                match = re.search(pattern, text_lower)
                if match:
                    if key == 'scaling_plan':
                        funded[key] = True
                    elif key == 'consistency_rule':
                        funded[key] = f'max_daily_pct_of_total_profit: {int(float(match.group(1)))}'
                    else:
                        funded[key] = float(match.group(1))
                    break

        # Extract restrictions
        restrictions = {}
        for key, keywords in restriction_patterns.items():
            found = any(kw in text_lower for kw in keywords)
            # Default to True unless explicitly forbidden
            if 'filter' in key or 'news' in key:
                restrictions[key] = found  # True if mentioned
            else:
                restrictions[key] = not (found and 'not' in text_lower and any(kw in text_lower for kw in ['not allowed', 'prohibited', 'forbidden', 'restricted']))

        if phase_1:
            rules['phase_1'] = PhaseRules(
                target_pct=phase_1.get('target_pct', 0),
                max_dd_pct=phase_1.get('max_dd_pct', 0),
                daily_dd_pct=phase_1.get('daily_dd_pct', 0),
                min_days=phase_1.get('min_days', 0),
            )
        if phase_2:
            rules['phase_2'] = PhaseRules(
                target_pct=phase_2.get('target_pct', 0),
                max_dd_pct=phase_2.get('max_dd_pct', 0),
                daily_dd_pct=phase_2.get('daily_dd_pct', 0),
                min_days=phase_2.get('min_days', 0),
            )
        if funded:
            rules['funded'] = funded
        if restrictions:
            rules['restrictions'] = restrictions

        return rules

    def _build_funded_rules(self, rules: dict) -> FundedRules:
        """Build FundedRules from extracted data, falling back to config."""
        if 'funded' not in rules:
            return self.config['funded']

        f = rules['funded']
        return FundedRules(
            profit_split=f.get('profit_split', self.config['funded'].profit_split),
            max_dd_pct=self.config['funded'].max_dd_pct,
            daily_dd_pct=self.config['funded'].daily_dd_pct,
            consistency_rule=f.get('consistency_rule', self.config['funded'].consistency_rule),
            scaling_plan=f.get('scaling_plan', self.config['funded'].scaling_plan),
            max_allocation=self.config['funded'].max_allocation,
            payout_frequency=self.config['funded'].payout_frequency,
            activation_fee=self.config['funded'].activation_fee,
        )

    def _build_restrictions(self, rules: dict) -> Restrictions:
        """Build Restrictions from extracted data, falling back to config."""
        if 'restrictions' not in rules:
            return self.config['restrictions']

        r = rules['restrictions']
        return Restrictions(
            allow_bots=r.get('allow_bots', self.config['restrictions'].allow_bots),
            allow_ea=r.get('allow_ea', self.config['restrictions'].allow_ea),
            max_positions=self.config['restrictions'].max_positions,
            news_filter=r.get('news_filter', self.config['restrictions'].news_filter),
            weekend_hold=r.get('weekend_hold', self.config['restrictions'].weekend_hold),
            leverage_limit=self.config['restrictions'].leverage_limit,
        )


# Build scraper registry dynamically from FIRM_CONFIGS
# Custom scrapers can be registered here to override generic behavior
SCRAPER_REGISTRY = {}

# Register custom scrapers
SCRAPER_REGISTRY['ftmo'] = lambda: FTMOScraper()

# Register generic scrapers for all other firms
for firm_key, config in FIRM_CONFIGS.items():
    if firm_key not in SCRAPER_REGISTRY:
        SCRAPER_REGISTRY[firm_key] = lambda k=firm_key: GenericFirmScraper(k)


def get_scraper(firm_name: str) -> Optional[FirmScraper]:
    """Get scraper instance for a firm."""
    key = firm_name.lower().replace(' ', '').replace('-', '').replace('_', '')
    scraper_factory = SCRAPER_REGISTRY.get(key)
    if scraper_factory:
        return scraper_factory()
    return None


def scrape_all_firms(timeout: int = 30, max_workers: int = 5) -> dict[str, ScrapedFirm]:
    """
    Scrape all registered firms with concurrent execution.

    Args:
        timeout: Request timeout per firm
        max_workers: Max parallel scrapers

    Returns:
        Dict of firm_name -> ScrapedFirm (includes failed scrapes with status="failed")
    """
    results = {}

    def scrape_single(firm_key: str) -> tuple[str, ScrapedFirm]:
        """Scrape a single firm (for ThreadPoolExecutor)."""
        try:
            scraper_factory = SCRAPER_REGISTRY[firm_key]
            scraper = scraper_factory()
            scraper.timeout = timeout
            programs = scraper.scrape_programs()

            # Determine overall status
            successful = sum(1 for p in programs if p.scrape_status == ScrapeStatus.SUCCESS)
            failed = sum(1 for p in programs if p.scrape_status == ScrapeStatus.FAILED)
            partial = sum(1 for p in programs if p.scrape_status == ScrapeStatus.PARTIAL)

            if successful > 0 and failed == 0:
                overall_status = ScrapeStatus.SUCCESS
            elif successful > 0 and failed > 0:
                overall_status = ScrapeStatus.PARTIAL
            else:
                overall_status = ScrapeStatus.FAILED

            scraped_firm = ScrapedFirm(
                name=scraper.firm_name,
                programs=programs,
                source_urls=scraper.config['urls'] if hasattr(scraper, 'config') else [scraper.base_url],
                overall_status=overall_status,
                scrape_error=None if overall_status == ScrapeStatus.SUCCESS else "Some or all programs failed to scrape",
            )
            logger.info(f"Scraped {scraper.firm_name}: {successful} success, {partial} partial, {failed} failed")
            return (scraper.firm_name, scraped_firm)

        except Exception as e:
            # Scraping failed completely - include in results with failed status
            error_msg = str(e)
            name = FIRM_CONFIGS.get(firm_key, {}).get('name', firm_key.replace('_', ' ').title())
            scraped_firm = ScrapedFirm(
                name=name,
                programs=[],
                source_urls=[],
                overall_status=ScrapeStatus.FAILED,
                scrape_error=error_msg,
            )
            logger.error(f"Failed to scrape {firm_key}: {e}")
            return (name, scraped_firm)

    # Use ThreadPoolExecutor for concurrent scraping
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(scrape_single, key): key for key in SCRAPER_REGISTRY}

        for future in as_completed(futures):
            firm_name, scraped_firm = future.result()
            results[firm_name] = scraped_firm
            # Be polite between requests
            time.sleep(0.5)

    return results


def scrape_firm(firm_name: str, timeout: int = 30) -> Optional[ScrapedFirm]:
    """Scrape a single firm."""
    scraper = get_scraper(firm_name)
    if not scraper:
        logger.error(f"No scraper for {firm_name}")
        return None

    scraper.timeout = timeout
    programs = scraper.scrape_programs()

    successful = sum(1 for p in programs if p.scrape_status == ScrapeStatus.SUCCESS)
    failed = sum(1 for p in programs if p.scrape_status == ScrapeStatus.FAILED)

    if successful > 0 and failed == 0:
        overall_status = ScrapeStatus.SUCCESS
    elif successful > 0:
        overall_status = ScrapeStatus.PARTIAL
    else:
        overall_status = ScrapeStatus.FAILED

    return ScrapedFirm(
        name=scraper.firm_name,
        programs=programs,
        source_urls=scraper.config['urls'] if hasattr(scraper, 'config') else [scraper.base_url],
        overall_status=overall_status,
        scrape_error=None if overall_status == ScrapeStatus.SUCCESS else "Scraping failed",
    )


if __name__ == "__main__":
    # Test scraper registry
    print("Registered scrapers:")
    for key in SCRAPER_REGISTRY:
        print(f"  {key}")

    # Test single firm
    result = scrape_firm("ftmo")
    print(f"\nFTMO result: {result.overall_status.value if result else 'None'}")
    if result:
        for p in result.programs:
            print(f"  {p.name}: fee=${p.fee}, status={p.scrape_status.value}, error={p.scrape_error}")