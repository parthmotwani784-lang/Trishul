#!/usr/bin/env python3
"""
Save scraped firm data to config/firms.yaml
Run after scrape_all_firms() completes
"""

import sys
sys.path.insert(0, r"C:\Users\motwa\Downloads\Trishul")

from scraper import scrape_all_firms, SCRAPER_REGISTRY, FIRM_CONFIGS
import yaml
import asyncio

async def main():
    print("Running firm scrapers...")
    results = await scrape_all_firms(timeout=30, max_workers=3)

    print(f"\nScraped {len(results)} firms:")
    for name, firm in results.items():
        successful = sum(1 for p in firm.programs if p.scrape_status.value == 'success')
        partial = sum(1 for p in firm.programs if p.scrape_status.value == 'partial')
        failed = sum(1 for p in firm.programs if p.scrape_status.value == 'failed')
        print(f"  {name}: {successful} success, {partial} partial, {failed} failed (overall: {firm.overall_status.value})")

    # Load existing firms.yaml
    with open("C:/Users/motwa/Downloads/Trishul/config/firms.yaml", 'r') as f:
        existing = yaml.safe_load(f)

    # Merge scraped data (preserving existing structure, updating with scraped data)
    for firm_name, scraped_firm in results.items():
        # Find matching key in existing
        matched = False
        for existing_key, existing_firm in existing.items():
            if existing_firm.get('name', '').lower().replace(' ', '').replace('-', '') == firm_name.lower().replace(' ', '').replace('-', ''):
                # Update with scraped programs
                if scraped_firm.programs:
                    existing_firm['programs'] = [p.to_dict() for p in scraped_firm.programs]
                    existing_firm['overall_status'] = scraped_firm.overall_status.value
                    existing_firm['scrape_error'] = scraped_firm.scrape_error
                    existing_firm['scraped_at'] = scraped_firm.scraped_at.isoformat() if scraped_firm.scraped_at else None
                    existing_firm['source_urls'] = scraped_firm.source_urls
                    print(f"Updated {existing_key} with scraped data")
                matched = True
                break

        if not matched:
            # Add new firm
            key = firm_name.lower().replace(' ', '').replace('-', '').replace('_', '')
            existing[key] = scraped_firm.to_dict()
            print(f"Added new firm: {key}")

    # Save updated firms.yaml
    with open("C:/Users/motwa/Downloads/Trishul/config/firms.yaml", 'w') as f:
        yaml.dump(existing, f, sort_keys=False, default_flow_style=False)

    print("\nSaved to config/firms.yaml")

if __name__ == "__main__":
    asyncio.run(main())