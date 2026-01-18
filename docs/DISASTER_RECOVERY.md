# Disaster Recovery Plan

## Recovery Time Objective (RTO)
**Target**: 4 hours

## Recovery Point Objective (RPO)
**Target**: 24 hours (daily backups)

## Backup Schedule
- **Daily**: Full database backup at 2:00 AM UTC
- **Weekly**: Archived backup uploaded to S3 (retained for 90 days)
- **Monthly**: Long-term archive (retained for 1 year)

## Recovery Procedures

### Scenario 1: Database Corruption

**Detection**: Health check failures, query errors

**Recovery Steps**:
1. Stop application: `docker-compose stop backend`
2. Identify latest valid backup: `ls -ltr /backups/`
3. Restore database: `./scripts/restore-database.sh /backups/bets_backup_YYYYMMDD_HHMMSS.sql.gz`
4. Verify data integrity: Run validation queries
5. Restart application: `docker-compose up -d backend`
6. Monitor logs: `docker-compose logs -f backend`

**Estimated time**: 30-60 minutes

### Scenario 2: Complete Server Loss

**Detection**: Server unreachable, AWS instance terminated

**Recovery Steps**:
1. Provision new server (AWS EC2, Render, etc.)
2. Install Docker and dependencies
3. Clone repository: `git clone https://github.com/alexneamtu/bets.git`
4. Download latest backup from S3: `aws s3 cp s3://bets-backups/backups/latest.sql.gz .`
5. Restore database: `./scripts/restore-database.sh latest.sql.gz`
6. Update environment variables
7. Deploy application: `docker-compose up -d`
8. Verify health: `curl http://localhost:8000/health`
9. Update DNS/load balancer

**Estimated time**: 2-4 hours

### Scenario 3: Accidental Data Deletion

**Detection**: User reports missing data

**Recovery Steps**:
1. Identify timestamp of deletion
2. Find backup before deletion: `ls /backups/ | grep YYYYMMDD`
3. Restore to temporary database: `createdb bets_temp`
4. Extract specific data: `pg_dump -t specific_table bets_temp`
5. Merge data into production
6. Verify with user

**Estimated time**: 1-2 hours

## Backup Verification

**Weekly**: Automated restore to test environment
```bash
#!/bin/bash
# Test restore process
./scripts/restore-database.sh /backups/latest.sql.gz --target=test_db
psql -d test_db -c "SELECT COUNT(*) FROM matches;"
```

## Contact Information

**On-Call Engineer**: +1-XXX-XXX-XXXX
**Escalation**: Technical Lead
**Notification**: Slack #incidents channel

## Backup Monitoring

- **Alert**: Backup job failure (PagerDuty)
- **Dashboard**: Backup size and duration trends (Grafana)
- **Verification**: Weekly automated restore test
