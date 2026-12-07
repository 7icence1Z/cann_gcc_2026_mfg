
#include <cstdio>
static struct QRep { ~QRep() {
  fprintf(stderr,
    "STAT QTRY=%lld QACC=%lld QRANGE=%lld QMAXQ=%lld QROWS=%lld QBIG=%lld "
    "QGRP=%lld QGRPUB=%lld SUMNQ=%lld QMAXSIZE=%lld QMINNQ=%lld SUMNQ_UB=%lld "
    "PREISSUE=%lld PREFIRE=%lld ORDOK=%lld\n",
    QTRY,QACC,QRANGE,QMAXQ,QROWS,QBIG,QGRP,QGRPUB,SUMNQ,QMAXSIZE,QMINNQ,SUMNQ_UB,
    PREISSUE,PREFIRE,ORDOK); } } g_qrep;
