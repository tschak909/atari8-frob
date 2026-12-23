/* Shared frob state between the two emulators (POSIX shared memory).
 * Both sides attach the same name; the first one in initialises it. */
#ifndef FROBSHM_H
#define FROBSHM_H
#include "frob.h"
#ifdef __cplusplus
extern "C" {
#endif
/* name like "/frob-rig"; NULL means $FROB_SHM, else "/frob". */
frob_shared_t *frobshm_attach(const char *name);
const char *frobshm_name(const char *name);
#ifdef __cplusplus
}
#endif
#endif
