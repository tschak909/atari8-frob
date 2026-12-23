#ifndef FROB_GLUE_H
#define FROB_GLUE_H
#include "atari.h"
extern int FROB_active;
int FROB_Initialise(void);
void FROB_Map(void);
void FROB_Frame(void);
UBYTE FROB_GetByte(UWORD addr, int no_side_effects);
void FROB_PutByte(UWORD addr, UBYTE byte);
#endif
