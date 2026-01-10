#!/usr/bin/env python3
"""
Replication of Trebbi et al. RegIndex using O*NET v30 data (Parallel version)
This script classifies tasks as regulation-related and computes RTI scores for occupations.
Uses concurrent API calls for faster processing.
"""

import pandas as pd
import re
from typing import Dict
import anthropic
import os
from tqdm import tqdm
import asyncio
from concurrent.futures import ThreadPoolExecutor
import time

# Tier 1 keywords (high precision, low false positives)
TIER1_KEYWORDS = [
    r'\bregulation\b',
    r'\bregulations\b',
    r'\bregulatory\b'
]

# Tier 2 keywords (broader, may have false positives)
TIER2_KEYWORDS = {
    'alternative_regulation': [
        r'\blaw\b', r'\blaws\b', r'\blegislation\b', r'\blegislative\b',
        r'\bstatute\b', r'\bstatutes\b', r'\bstatutory\b',
        r'\bordinance\b', r'\bordinances\b',
        r'\bcode\b', r'\bcodes\b',
        r'\bstandards\b',
        r'\bpublic policy\b', r'\bpublic policies\b',
        r'\blicense\b', r'\blicenses\b', r'\blicensing\b',
        r'\bpermit\b', r'\bpermits\b',
        r'\bcertification\b', r'\bcertifications\b'
    ],
    'government_agencies': [
        r'\bgovernment\b', r'\bgovernments\b', r'\bgovernmental\b',
        r'\bfederal\b', r'\blegislature\b',
        r'\bpolicy maker\b', r'\bpolicy makers\b',
        r'\bgoverning agency\b', r'\bgoverning agencies\b',
        r'\bpublic agency\b', r'\bpublic agencies\b'
    ],
    'compliance_actions': [
        r'\bcompliance\b', r'\bnoncompliance\b'
    ]
}


def check_tier1_match(task_text: str) -> bool:
    """Check if task matches Tier 1 keywords."""
    task_lower = task_text.lower()
    for pattern in TIER1_KEYWORDS:
        if re.search(pattern, task_lower):
            return True
    return False


def check_tier2_match(task_text: str) -> bool:
    """Check if task matches Tier 2 keywords."""
    task_lower = task_text.lower()
    for category, patterns in TIER2_KEYWORDS.items():
        for pattern in patterns:
            if re.search(pattern, task_lower):
                return True
    return False


def classify_task_with_ai(task_text: str, tier: int, client: anthropic.Anthropic) -> Dict:
    """
    Use AI to:
    1. Determine if the matched task is a false positive
    2. Count the number of focuses in the task statement
    3. Count how many focuses are regulation-related
    """

    prompt = f"""You are analyzing task statements from O*NET to identify regulation-related tasks.

Task Statement: "{task_text}"

This task was matched using {'Tier 1 keywords (regulation, regulations, regulatory)' if tier == 1 else 'Tier 2 keywords (laws, statutes, compliance, government, licenses, etc.)'}.

Please analyze this task and provide:

1. IS_REGULATION_RELATED: Is this task genuinely related to government regulation/regulatory compliance?
   - Answer "yes" or "no"
   - False positives to exclude:
     * "code/codes" referring to computer programming
     * "permit/permits" used as a verb (allow) rather than noun (government permit)
     * "government" mentioned but unrelated to regulation (e.g., selling to government as customer)
     * "standards" referring to quality/technical standards without regulatory context
     * "license/licenses" referring to software licenses, not government licenses

2. TOTAL_FOCUSES: How many distinct focuses/activities does this task statement contain?
   - Count separate activities mentioned (usually separated by commas or "and")
   - Example: "maintain awareness of advances in medicine, government regulations, and financing options" has 3 focuses

3. REGULATION_FOCUSES: How many of these focuses are regulation-related?
   - Count only the focuses specifically about government regulation/compliance

4. REASONING: Brief explanation of your classification

Respond in this exact format:
IS_REGULATION_RELATED: [yes/no]
TOTAL_FOCUSES: [number]
REGULATION_FOCUSES: [number]
REASONING: [your explanation]"""

    try:
        message = client.messages.create(
            model="claude-sonnet-4-5-20250929",
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}]
        )

        response_text = message.content[0].text

        # Parse response
        is_reg_related = "yes" in re.search(r'IS_REGULATION_RELATED:\s*(\w+)', response_text, re.IGNORECASE).group(1).lower()
        total_focuses = int(re.search(r'TOTAL_FOCUSES:\s*(\d+)', response_text).group(1))
        reg_focuses = int(re.search(r'REGULATION_FOCUSES:\s*(\d+)', response_text).group(1))
        reasoning = re.search(r'REASONING:\s*(.+)', response_text, re.DOTALL).group(1).strip()

        return {
            'is_regulation_related': is_reg_related,
            'total_focuses': total_focuses,
            'regulation_focuses': reg_focuses,
            'reasoning': reasoning
        }
    except Exception as e:
        # Silent error handling - just return negative result
        return {
            'is_regulation_related': False,
            'total_focuses': 1,
            'regulation_focuses': 0,
            'reasoning': f'Error: {str(e)}'
        }


def process_batch(batch_data, client):
    """Process a batch of tasks."""
    results = []
    for idx, task_text, tier in batch_data:
        result = classify_task_with_ai(task_text, tier, client)
        results.append((idx, result))
    return results


def process_tasks_parallel(df: pd.DataFrame, api_key: str, max_workers: int = 15) -> pd.DataFrame:
    """Process all tasks: keyword matching and AI annotation (parallel version)."""

    print(f"Total tasks in O*NET v30: {len(df)}")

    # Initialize columns
    df['tier1_match'] = df['Task'].apply(check_tier1_match)
    df['tier2_match'] = df['Task'].apply(check_tier2_match)
    df['keyword_match'] = df['tier1_match'] | df['tier2_match']
    df['tier'] = df.apply(lambda row: 1 if row['tier1_match'] else (2 if row['tier2_match'] else 0), axis=1)

    print(f"Tasks matching Tier 1 keywords: {df['tier1_match'].sum()}")
    print(f"Tasks matching Tier 2 keywords only: {(df['tier2_match'] & ~df['tier1_match']).sum()}")
    print(f"Total keyword matches: {df['keyword_match'].sum()}")

    # Initialize AI annotation columns
    df['is_regulation_related'] = False
    df['total_focuses'] = 1
    df['regulation_focuses'] = 0
    df['ai_reasoning'] = ''
    df['regulation_relatedness'] = 0.0

    # Process matched tasks with AI in parallel
    matched_tasks = df[df['keyword_match']].copy()

    print(f"\nProcessing {len(matched_tasks)} matched tasks with AI annotation (parallel, {max_workers} workers)...")

    # Prepare batches
    batch_size = max_workers
    tasks_data = [(idx, df.loc[idx, 'Task'], df.loc[idx, 'tier']) for idx in matched_tasks.index]
    batches = [tasks_data[i:i + batch_size] for i in range(0, len(tasks_data), batch_size)]

    # Process batches in parallel
    client = anthropic.Anthropic(api_key=api_key)

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = []
        for batch in batches:
            future = executor.submit(process_batch, batch, client)
            futures.append(future)

        # Collect results with progress bar
        for future in tqdm(futures, desc="Processing batches"):
            batch_results = future.result()
            for idx, result in batch_results:
                df.loc[idx, 'is_regulation_related'] = result['is_regulation_related']
                df.loc[idx, 'total_focuses'] = result['total_focuses']
                df.loc[idx, 'regulation_focuses'] = result['regulation_focuses']
                df.loc[idx, 'ai_reasoning'] = result['reasoning']

    # Calculate regulation-relatedness value
    # Tier 1 = 1.0, Tier 2 = 0.75
    # Multiply by (regulation_focuses / total_focuses)
    df['base_value'] = df['tier'].map({1: 1.0, 2: 0.75, 0: 0.0})
    df['focus_ratio'] = df.apply(
        lambda row: row['regulation_focuses'] / row['total_focuses'] if row['total_focuses'] > 0 else 0,
        axis=1
    )
    df['regulation_relatedness'] = df.apply(
        lambda row: row['base_value'] * row['focus_ratio'] if row['is_regulation_related'] else 0.0,
        axis=1
    )

    print(f"\nFinal regulation-related tasks (after AI filtering): {df['is_regulation_related'].sum()}")
    print(f"Mean regulation-relatedness value: {df[df['is_regulation_related']]['regulation_relatedness'].mean():.3f}")
    print(f"Std regulation-relatedness value: {df[df['is_regulation_related']]['regulation_relatedness'].std():.3f}")

    return df


def compute_rti(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute Regulation Task Intensity (RTI) for each occupation.
    Note: O*NET v30 doesn't include task importance ratings in the Task Statements file.
    We'll need to check if there's a separate importance file, otherwise use equal weights.
    """

    # For now, compute RTI as simple average of regulation_relatedness per occupation
    # TODO: If task importance ratings are available, use weighted average

    rti_df = df.groupby(['O*NET-SOC Code', 'Title']).agg({
        'regulation_relatedness': 'mean',
        'Task': 'count',
        'is_regulation_related': 'sum'
    }).reset_index()

    rti_df.columns = ['ONET_Code', 'Occupation_Title', 'RTI', 'Total_Tasks', 'Regulation_Tasks']
    rti_df = rti_df.sort_values('RTI', ascending=False)

    return rti_df


def main():
    """Main execution function."""

    # Get API key
    api_key = os.environ.get('ANTHROPIC_API_KEY')
    if not api_key:
        raise ValueError("Please set ANTHROPIC_API_KEY environment variable")

    # Load data
    print("Loading O*NET Task Statements...")
    df = pd.read_excel('ONET Task Statements.xlsx')

    # Process tasks in parallel
    df_processed = process_tasks_parallel(df, api_key, max_workers=15)

    # Save detailed results
    print("\nSaving detailed task-level results...")
    df_processed.to_excel('RegIndex_Tasks_Detailed.xlsx', index=False)

    # Compute RTI scores
    print("\nComputing RTI scores by occupation...")
    rti_df = compute_rti(df_processed)

    # Save RTI results
    rti_df.to_excel('RegIndex_RTI_by_Occupation.xlsx', index=False)

    # Display top 25 occupations
    print("\n" + "="*80)
    print("TOP 25 OCCUPATIONS BY REGULATION TASK INTENSITY (RTI)")
    print("="*80)
    print(rti_df.head(25).to_string(index=False))

    # Save top 25 separately
    rti_df.head(25).to_excel('RegIndex_Top25_Occupations.xlsx', index=False)

    print("\n" + "="*80)
    print("SUMMARY STATISTICS")
    print("="*80)
    print(f"Total occupations: {len(rti_df)}")
    print(f"Mean RTI: {rti_df['RTI'].mean():.4f}")
    print(f"Median RTI: {rti_df['RTI'].median():.4f}")
    print(f"Max RTI: {rti_df['RTI'].max():.4f} ({rti_df.iloc[0]['Occupation_Title']})")

    print("\nFiles created:")
    print("  - RegIndex_Tasks_Detailed.xlsx (all tasks with annotations)")
    print("  - RegIndex_RTI_by_Occupation.xlsx (RTI scores for all occupations)")
    print("  - RegIndex_Top25_Occupations.xlsx (top 25 occupations)")


if __name__ == '__main__':
    main()
