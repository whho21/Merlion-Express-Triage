"""Synthetic-only provider for the API starter; never used by production."""
class SyntheticProvider:
    available = True
    # self.calls will track the number of times the provider has been called
    def __init__(self):
        self.calls = 0

    # Simulates resolving an order based on the provided text, where
    # the text may contain keywords like 'empty' to simulate different scenarios
    def resolve(self, text):
        self.calls += 1
        candidates = []
        # If the text contains 'empty', no candidates will be added
        if 'empty' not in text:
            # version is only used to differentiate synthetic candidates
            for version in ('v1', 'v2'):
                # For each version, create a synthetic identity and add it to the candidates list
                identity = {'system_version':version, 'order_id':12345}
                # Candidate is to represent a synthetic order for this version
                candidates.append({**identity, 'created':'2026-02-01', 'citation':{'type':'sql', 'source_id':'sql:synthetic', 'ref':'synthetic_orders', 'locator':'order:row', 'record_key':identity}})
        return {'status':'found' if candidates else 'not_found', 'source_version':'synthetic-v1', 'received_date':'2026-03-01', 'candidates':candidates}
    
    # Simulates revalidating an order based on the provided version, received date, and identity
    def revalidate(self, version, received, identity):
        return self.resolve('order 12345')
