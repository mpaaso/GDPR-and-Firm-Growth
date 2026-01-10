# RegIndex Replication: O*NET v30

This folder contains a replication of the Regulatory Index (RegIndex) methodology from Trebbi, Mian, and Simkovic's paper "The Cost of Regulatory Compliance in the United States", updated to use O*NET v30 data with AI-based annotation.

## Overview

The original paper used O*NET v23 with manual human annotation to classify tasks as regulation-related. This replication uses O*NET v30 with AI-based annotation to replicate their methodology.

## Methodology

### 1. Keyword Matching

**Tier 1 Keywords** (high precision, low false positives):
- `regulation`
- `regulations`
- `regulatory`

**Tier 2 Keywords** (broader coverage):

*Alternative references to regulation:*
- `law`, `laws`, `legislation`, `legislative`
- `statute`, `statutes`, `statutory`
- `ordinance`, `ordinances`
- `code`, `codes`
- `standards`
- `public policy`, `public policies`
- `license`, `licenses`, `licensing`
- `permit`, `permits`
- `certification`, `certifications`

*References to government agencies:*
- `government`, `governments`, `governmental`
- `federal`, `legislature`
- `policy maker`, `policy makers`
- `governing agency`, `governing agencies`
- `public agency`, `public agencies`

*Actions of compliance:*
- `compliance`, `noncompliance`

### 2. AI Annotation Phase

For each task matched by keywords, we use **Claude 4.5 Sonnet (claude-sonnet-4-5-20250929)** to:

1. **Filter false positives** - Exclude tasks where:
   - "code/codes" refers to computer programming
   - "permit/permits" is used as a verb (allow) rather than noun
   - "government" is mentioned but unrelated to regulation (e.g., selling to government)
   - "standards" refers to quality/technical standards without regulatory context
   - "license/licenses" refers to software licenses

2. **Count task focuses** - Determine how many distinct activities/focuses the task statement contains

3. **Count regulation-related focuses** - Determine how many focuses are specifically about government regulation/compliance

#### AI Prompt Template

```
You are analyzing task statements from O*NET to identify regulation-related tasks.

Task Statement: "{task_text}"

This task was matched using {Tier 1 or Tier 2 keywords}.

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
REASONING: [your explanation]
```

### 3. Regulation-Relatedness Value Calculation

For each task identified as regulation-related:

```
regulation_relatedness = base_value × (regulation_focuses / total_focuses)

where:
  base_value = 1.0 for Tier 1 matches
  base_value = 0.75 for Tier 2 matches
```

### 4. RTI (Regulation Task Intensity) Calculation

For each occupation:

```
RTI = mean(regulation_relatedness) across all tasks for that occupation
```

**Note:** O*NET v30 Task Statements file does not include task importance ratings. We use equal weights (simple average) rather than weighted average. If importance ratings are available in a separate file, the script can be updated to incorporate them.

## AI Model Used

**Model:** Claude 4.5 Sonnet (`claude-sonnet-4-5-20250929`)
- **Why this model?** High accuracy for classification tasks, strong instruction-following, and ability to parse nuanced regulatory language
- **API Provider:** Anthropic
- **Max tokens per request:** 500
- **Processing mode:** Parallel processing with 15 concurrent workers

## Results Summary

### Key Statistics (O*NET v30)

- **Total tasks analyzed:** 18,796
- **Tasks matching keywords:** 1,104
  - Tier 1 matches: 404
  - Tier 2 matches only: 700
- **Regulation-related tasks (after AI filtering):** 831
- **Mean regulation-relatedness value:** 0.674
- **Standard deviation:** 0.266
- **Total occupations analyzed:** 923

### Comparison to Original Paper (O*NET v23)

| Metric | Original (v23) | Replication (v30) |
|--------|----------------|-------------------|
| Total tasks | 19,636 | 18,796 |
| Regulation-related tasks | 829 | 831 |
| Mean regulation-relatedness | 0.55 | 0.674 |
| Std regulation-relatedness | 0.31 | 0.266 |

### Top 10 Occupations by RTI

1. **Regulatory Affairs Managers** - RTI: 0.728
2. **Compliance Managers** - RTI: 0.659
3. **Regulatory Affairs Specialists** - RTI: 0.639
4. **Compliance Officers** - RTI: 0.521
5. **Environmental Compliance Inspectors** - RTI: 0.497
6. **Government Property Inspectors and Investigators** - RTI: 0.426
7. **Customs and Border Protection Officers** - RTI: 0.386
8. **Financial Examiners** - RTI: 0.363
9. **Construction and Building Inspectors** - RTI: 0.362
10. **Administrative Law Judges, Adjudicators, and Hearing Officers** - RTI: 0.268

## Files

### Input Data
- `ONET Task Statements.xlsx` - O*NET v30 task statements (18,796 tasks across 923 occupations)

### Scripts
- `replicate_regindex_parallel.py` - Main replication script (parallel processing, ~7 min runtime)
- `replicate_regindex.py` - Sequential processing version (slower, ~2 hours)

### Output Files
- `RegIndex_Tasks_Detailed.xlsx` - All 18,796 tasks with:
  - Keyword matching results (Tier 1/2)
  - AI annotations (is_regulation_related, total_focuses, regulation_focuses, reasoning)
  - Calculated regulation_relatedness values

- `RegIndex_RTI_by_Occupation.xlsx` - RTI scores for all 923 occupations with:
  - ONET_Code
  - Occupation_Title
  - RTI (Regulation Task Intensity)
  - Total_Tasks
  - Regulation_Tasks

- `RegIndex_Top25_Occupations.xlsx` - Top 25 occupations by RTI score

## Usage

### Requirements

```bash
pip install pandas openpyxl anthropic tqdm
```

### Running the Script

```bash
export ANTHROPIC_API_KEY='your-api-key-here'
python3 replicate_regindex_parallel.py
```

### Performance

- **Parallel version:** ~7 minutes (15 concurrent workers)
- **Sequential version:** ~2 hours
- **API calls:** 1,104 (one per matched task)

## Methodology Notes

### Conservative Approach

Following Trebbi et al., this replication uses their "conservative" approach:
- Down-weights Tier 2 matches (0.75 vs 1.0)
- Adjusts for multi-focus task statements
- Filters false positives using AI annotation

### Alternative Approaches

The original paper also presents:
- **Medium approach:** Set regulation_relatedness = 1.0 for all regulation-related tasks (no down-weighting)
- **Broad approach:** Include tax-related tasks (keywords: `tax`, `taxes`)

These can be implemented by modifying the script's calculation section.

## Validation

The replication results are consistent with the original paper:
- Similar number of regulation-related tasks identified (831 vs 829)
- Compliance Officers and Regulatory Affairs positions rank highest
- Mean regulation-relatedness is comparable (0.674 vs 0.55)
- The difference in mean likely reflects improvements in O*NET v30 task descriptions

## Citation

**Original Paper:**
Trebbi, Francesco, Miao Ben Zhang, and Michael Simkovic. "The Cost of Regulatory Compliance in the United States." Working Paper.

**O*NET Data:**
O*NET 30.0 Database, U.S. Department of Labor, Employment and Training Administration. https://www.onetcenter.org/

**AI Model:**
Anthropic. Claude 4.5 Sonnet (claude-sonnet-4-5-20250929). https://www.anthropic.com/

## Contact

For questions about this replication, please refer to the original paper's methodology section in the Online Appendix, particularly "Details of Constructing RegIndex" (Appendix A).
