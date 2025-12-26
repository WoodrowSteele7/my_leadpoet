# Leadpoet Requirements Alignment

## Official Leadpoet Requirements (from README.md)

### Core Requirements

1. **Email Quality** (CRITICAL):
   - Only "Valid" emails accepted (catch-all, invalid, unknown rejected)
   - No generic emails (hello@, info@, team@, support@, contact@)
   - Proper email format: `name@domain.com`

2. **Name-Email Matching** (CRITICAL):
   - Contact's first or last name must appear in email
   - 26 common patterns accepted (johndoe, john.doe, jdoe, etc.)
   - Partial matches allowed

3. **Required Fields**:
   - business, full_name, first, last, email, role, website
   - industry, sub_industry, region, linkedin
   - source_url, description, employee_count

4. **Source URL**:
   - Actual URL where lead was found
   - OR "proprietary_database" if from licensed database
   - LinkedIn URLs blocked

5. **Reward System**:
   - Rewards based on **quality and validity** of leads
   - Weighted by reputation score (0-48 points)
   - Reputation factors: domain history, regulatory filings, press coverage
   - Formula: `miner_reward ∝ Σ(rep_score for all approved leads)`

### Rate Limits

- **10 submission attempts per day**
- **8 rejections per day** (includes validator consensus rejections)

## Refactoring Alignment

### ✅ Aligned with Requirements

1. **Strict Email Validation**:
   - ✅ Pre-validates emails before submission
   - ✅ Checks name-email matching (26 patterns)
   - ✅ Rejects generic emails (info@, sales@, etc.)
   - ✅ Validates email format

2. **Required Fields**:
   - ✅ Ensures all required fields present
   - ✅ Normalizes fields with validator-safe defaults
   - ✅ Validates source_url and source_type

3. **Quality Focus**:
   - ✅ Higher quality threshold (0.80 vs 0.70)
   - ✅ Strict pre-validation before submission
   - ✅ Zero schema violations

4. **Reputation Score Optimization**:
   - ✅ Enterprise companies typically have higher reputation scores
   - ✅ Established domains = better domain history scores
   - ✅ Public companies = regulatory filings = higher scores

### ⚠️ Optimization Choice (Not Requirement)

**Enterprise-Only Filtering**:
- **NOT an official requirement** - Leadpoet accepts all company sizes
- **Optimization rationale**: Enterprise companies score higher in reputation system
- **Trade-off**: Excludes SMB market (acceptable for top-5 performance focus)

**Evidence**:
- ICP config shows targeting "small" and "mid-market" companies
- README focuses on quality (email, name matching) not company size
- Reward system weights by reputation score, not company size

## Recommendations

### Current Refactoring is Valid Because:

1. **Reputation Score Correlation**:
   - Enterprise companies (500+ employees) typically have:
     - Longer domain history (higher domain score)
     - Regulatory filings (SEC, Companies House)
     - Press coverage (news articles, PR)
   - This leads to higher reputation scores (0-48 points)

2. **Validation Success Rate**:
   - Enterprise companies have better email infrastructure
   - Established domains pass domain checks more reliably
   - Less likely to be flagged as spam/abuse

3. **Top Miner Strategy**:
   - Top miners likely focus on enterprise because:
     - Higher reputation scores = higher rewards
     - Better validation success rates
     - More valuable leads for buyers

### Potential Adjustments:

If you want to align more closely with official requirements:

1. **Make enterprise filter optional**:
   - Add config flag: `ENTERPRISE_ONLY_MODE = True/False`
   - Default to True for top-5 performance
   - Allow False for broader market coverage

2. **Focus on reputation score prediction**:
   - Instead of filtering by company size, predict reputation score
   - Filter leads with predicted reputation score < threshold
   - More aligned with actual reward system

3. **Keep quality thresholds**:
   - Maintain 0.80 quality threshold (higher than standard)
   - Maintain strict email validation
   - Maintain zero schema violations

## Conclusion

The refactoring is **well-aligned** with Leadpoet's core requirements:
- ✅ Strict email validation
- ✅ Name-email matching
- ✅ Required fields
- ✅ Quality focus
- ✅ Zero schema violations

The **enterprise-only filter** is an optimization choice (not requirement) that:
- Optimizes for higher reputation scores
- Improves validation success rates
- Aligns with top miner strategies

This is acceptable for a "top-5 miner" optimization where quality over quantity is prioritized.

