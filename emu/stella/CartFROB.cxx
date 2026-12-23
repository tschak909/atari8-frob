//============================================================================
// CartFROB: see CartFROB.hxx.
//============================================================================
#include <cstdlib>

#include "System.hxx"
#include "CartFROB.hxx"

extern "C" {
#include "frob/frobshm.h"
}

CartridgeFROB::CartridgeFROB(ByteSpan image, string_view md5,
                             const Settings& settings)
  : Cartridge(settings, md5)
{
  mySh = frobshm_attach(nullptr);
  if(!mySh)
    throw std::runtime_error("FROB: no shared memory");
  frob_vcs_init(&myVcs, mySh, frob_stub_image, &frob_stub_syms);
  // FROB_LAG=N: look at requests only every N accesses. The real board
  // handles them between accesses, so this only makes the 800 wait.
  if(const char* l = std::getenv("FROB_LAG"); l && std::atoi(l) > 1)
    myLag = static_cast<uInt32>(std::atoi(l));
  // FROB_LOAD_ROM=1: also copy Stella's ROM file into the image (the 800 normally writes it)
  if(const char* f = std::getenv("FROB_LOAD_ROM"); f && *f == '1')
    for(size_t i = 0; i < 4096 && i < image.size(); ++i)
      mySh->image[i] = image[i];
}

CartridgeFROB::~CartridgeFROB()
{
  if(mySh)
    frob_vcs_power(&myVcs, 0);
}

void CartridgeFROB::reset()
{
  Cartridge::reset();
  frob_vcs_power(&myVcs, 0);   // a 2600 power cycle
  frob_vcs_power(&myVcs, 1);
  myLastOff = 0xFFFF;
  myHavePending = false;
}

void CartridgeFROB::install(System& system)
{
  mySystem = &system;
  const System::PageAccess access(this, System::PageAccessType::READWRITE);
  for(uInt16 addr = 0x1000; addr < 0x2000; addr += System::PAGE_SIZE)
    mySystem->setPageAccess(addr, access);
  frob_vcs_power(&myVcs, 1);
}

// One bus cycle in cart space. The real board sees an address held over
// consecutive cycles as one access, and a write's data as the last
// sample before the address moves: mirror both.
uInt8 CartridgeFROB::access(uInt16 address, bool write, uInt8 value)
{
  const uInt16 off = address & 0x0FFF;
  const uInt64 cyc = mySystem->cycles();
  const bool same = off == myLastOff && cyc == myLastCycle + 1;
  myLastCycle = cyc;
  if(!same)
  {
    if(myHavePending)
      frob_vcs_data(&myVcs, myPending);
    myHavePending = false;
    if(++myLagCount >= myLag)
    {
      myLagCount = 0;
      frob_vcs_idle(&myVcs);
    }
    const int d = frob_vcs_access(&myVcs, off);
    myLastOff = off;
    myLastByte = d < 0 ? mySystem->getDataBusState() : static_cast<uInt8>(d);
  }
  if(write)
  {
    myPending = value;
    myHavePending = true;
  }
  return myLastByte;
}

uInt8 CartridgeFROB::peek(uInt16 address)
{
  return access(address, false, 0);
}

bool CartridgeFROB::poke(uInt16 address, uInt8 value)
{
  access(address, true, value);
  return false;
}

uInt8 CartridgeFROB::peekOob(uInt16 address)
{
  return mySh->image[address & 0x0FFF];
}

bool CartridgeFROB::patch(uInt16 address, uInt8 value)
{
  mySh->image[address & 0x0FFF] = value;
  return true;
}

ByteSpan CartridgeFROB::getImage() const
{
  return {mySh->image, 4096};
}
